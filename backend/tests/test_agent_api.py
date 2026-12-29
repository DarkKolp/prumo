"""O endpoint do chat: o pedido, a conversa guardada e quem a pode continuar."""

import uuid

import httpx
import openai
import pytest
from fakes import FakeModel, asks
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.base import empty_checkpoint
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from app import services
from app.agent import loop, tools
from app.agent.checkpoint import psycopg_url
from app.agent.graph import MAX_HISTORY, history_for_model
from app.agent.router import AGENTS, get_checkpointer
from app.auth import current_user
from app.config import settings
from app.main import app

URL = "/agent/personal/messages"
DAY = {"space": "Pessoal", "day": "2026-12-16"}


def say(client, text="Olá", conversation=None):
    body = {"conversation_id": str(conversation or uuid.uuid4()), "message": text}
    return client.post(URL, json=body)


# ---------- o pedido ----------


def test_replies_with_the_model_answer(client, use_model):
    model = use_model(FakeModel("Olá! Em que posso ajudar?"))
    response = say(client)
    assert response.status_code == 200
    assert response.json() == {"reply": "Olá! Em que posso ajudar?"}
    assert model.history == ["Olá"]
    # O prompt e as ferramentas são os do agente pedido.
    assert model.system.startswith(AGENTS["personal"].prompt)
    assert model.tool_names == AGENTS["personal"].tools


def test_unknown_agent_is_404(client, use_model):
    body = {"conversation_id": str(uuid.uuid4()), "message": "Olá"}
    assert client.post("/agent/nope/messages", json=body).status_code == 404


def test_without_key_is_503(client, monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", None)
    assert say(client).status_code == 503


@pytest.mark.parametrize(
    "change", [{"conversation_id": "1"}, {"message": ""}, {"message": "a" * 4001}]
)
def test_invalid_message_is_422(client, use_model, change):
    model = use_model(FakeModel())
    body = {"conversation_id": str(uuid.uuid4()), "message": "Olá"} | change
    assert client.post(URL, json=body).status_code == 422
    assert model.received == []


def test_model_failure_is_502(client, use_model):
    request = httpx.Request("POST", "https://openrouter.ai")
    use_model(FakeModel(openai.APIConnectionError(request=request)))
    assert say(client).status_code == 502


def test_gives_up_when_the_model_never_stops_asking(client, use_model):
    use_model(FakeModel(*[asks(("list_tasks", DAY)) for _ in range(10)]))
    assert say(client).json() == {"reply": loop.GAVE_UP}


# ---------- a conversa guardada ----------


def test_conversation_continues(client, use_model):
    model = use_model(FakeModel("Um.", "Dois."))
    conversation = uuid.uuid4()
    say(client, "Primeira", conversation)
    say(client, "Segunda", conversation)
    assert model.history == ["Primeira", "Um.", "Segunda"]


def test_new_id_starts_from_zero(client, use_model):
    model = use_model(FakeModel("Um.", "Dois."))
    say(client, "Primeira")
    say(client, "Segunda")
    assert model.history == ["Segunda"]


def test_nobody_continues_another_persons_conversation(client, use_model, session):
    model = use_model(FakeModel("Guardado.", "Olá, Bob."))
    conversation = uuid.uuid4()
    say(client, "Segredo da Alice", conversation)

    bob = services.ensure_user(session, uuid.uuid4(), "bob@example.com")
    app.dependency_overrides[current_user] = lambda: bob
    say(client, "O que disse ela?", conversation)
    assert model.history == ["O que disse ela?"]


def test_conversation_survives_a_tool_crash(client, use_model, monkeypatch):
    """O pedido de ferramenta fica guardado sem resposta: não pode voltar ao modelo."""

    def crash(*args):
        raise RuntimeError("base em baixo")

    model = use_model(FakeModel(asks(("list_tasks", DAY)), "Já voltei."))
    conversation = uuid.uuid4()
    with monkeypatch.context() as patch:
        patch.setattr(tools, "list_tasks", crash)
        with pytest.raises(RuntimeError):
            say(client, "O que tenho hoje?", conversation)

    assert say(client, "E agora?", conversation).json() == {"reply": "Já voltei."}
    assert model.history == ["O que tenho hoje?", "E agora?"]


def test_conversation_is_kept_in_postgres(client, use_model, engine):
    """O mesmo com o PostgresSaver verdadeiro, e uma pool nova entre as duas mensagens,
    como se a app tivesse reiniciado."""
    model = use_model(FakeModel("Um.", "Dois."))
    conversation = uuid.uuid4()
    url = psycopg_url(engine.url.render_as_string(hide_password=False))
    options = {"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}
    for text in ["Primeira", "Segunda"]:
        with ConnectionPool(url, min_size=1, kwargs=options) as pool:
            saver = PostgresSaver(pool)
            saver.setup()
            # Só é chamado dentro desta volta do ciclo, com o saver certo.
            app.dependency_overrides[get_checkpointer] = lambda: saver  # noqa: B023
            assert say(client, text, conversation).status_code == 200
    assert model.history == ["Primeira", "Um.", "Segunda"]


# ---------- o que segue para o modelo ----------


def test_long_history_is_cut_at_a_user_message():
    messages = []
    for _ in range(20):
        call = asks(("list_tasks", DAY))
        result = ToolMessage("{}", tool_call_id=call.tool_calls[0]["id"])
        messages += [HumanMessage("pergunta"), call, result, AIMessage("resposta")]

    sent = history_for_model(messages)
    assert len(sent) <= MAX_HISTORY
    assert sent == messages[-len(sent) :]  # as últimas, por ordem
    assert isinstance(sent[0], HumanMessage)


# ---------- ler a conversa guardada ----------


def read(client, conversation, agent="personal"):
    return client.get(f"/agent/{agent}/conversations/{conversation}")


def user(content):
    return {"role": "user", "content": content}


def assistant(content):
    return {"role": "assistant", "content": content}


def test_reading_returns_only_what_was_said(client, use_model):
    """Ficam de fora o prompt, o pedido de ferramenta (mesmo com texto), o resultado
    da ferramenta e a resposta vazia."""
    call = asks(("list_tasks", DAY))
    call.content = "Vou ver as tarefas."
    use_model(FakeModel(call, "Não tens nada.", ""))
    conversation = uuid.uuid4()
    say(client, "O que tenho hoje?", conversation)
    say(client, "E amanhã?", conversation)

    response = read(client, conversation)
    assert response.status_code == 200
    assert response.json() == {
        "messages": [
            user("O que tenho hoje?"),
            assistant("Não tens nada."),
            user("E amanhã?"),
        ]
    }


def test_another_persons_conversation_reads_like_a_missing_one(
    client, use_model, session, alice
):
    use_model(FakeModel("Guardado."))
    conversation = uuid.uuid4()
    say(client, "Segredo da Alice", conversation)

    bob = services.ensure_user(session, uuid.uuid4(), "bob@example.com")
    app.dependency_overrides[current_user] = lambda: bob
    theirs = read(client, conversation)
    missing = read(client, uuid.uuid4())
    assert theirs.status_code == missing.status_code == 404
    assert theirs.json() == missing.json() == {"detail": "Conversa não encontrada"}

    app.dependency_overrides[current_user] = lambda: alice
    assert read(client, conversation).json() == {
        "messages": [user("Segredo da Alice"), assistant("Guardado.")]
    }


def test_reading_with_a_bad_id_or_unknown_agent(client):
    assert read(client, "1").status_code == 422
    response = read(client, uuid.uuid4(), agent="nope")
    assert response.status_code == 404
    assert response.json() == {"detail": "Agente não encontrado"}


def test_message_the_model_failed_on_is_read_without_an_answer(client, use_model):
    """O modelo falha a meio, já depois de uma ferramenta; a pessoa volta a enviar."""
    request = httpx.Request("POST", "https://openrouter.ai")
    error = openai.APIConnectionError(request=request)
    use_model(FakeModel(asks(("list_tasks", DAY)), error, "Já voltei."))
    conversation = uuid.uuid4()

    assert say(client, "O que tenho hoje?", conversation).status_code == 502
    assert read(client, conversation).json() == {
        "messages": [user("O que tenho hoje?")]
    }

    say(client, "O que tenho hoje?", conversation)
    assert read(client, conversation).json() == {
        "messages": [
            user("O que tenho hoje?"),
            user("O que tenho hoje?"),
            assistant("Já voltei."),
        ]
    }


def test_giving_up_text_is_not_read_back(client, use_model):
    use_model(FakeModel(*[asks(("list_tasks", DAY)) for _ in range(10)]))
    conversation = uuid.uuid4()
    assert say(client, "Olá", conversation).json() == {"reply": loop.GAVE_UP}
    assert read(client, conversation).json() == {"messages": [user("Olá")]}


def test_long_conversation_is_read_whole(client, use_model):
    turns = MAX_HISTORY // 2 + 5
    use_model(FakeModel(*[f"Resposta {i}" for i in range(turns)]))
    conversation = uuid.uuid4()
    expected = []
    for i in range(turns):
        say(client, f"Pergunta {i}", conversation)
        expected += [user(f"Pergunta {i}"), assistant(f"Resposta {i}")]

    assert read(client, conversation).json() == {"messages": expected}


def test_reading_does_not_need_the_model(client, use_model, monkeypatch):
    model = use_model(FakeModel("Olá!"))
    conversation = uuid.uuid4()
    say(client, "Olá", conversation)

    monkeypatch.setattr(settings, "openrouter_api_key", None)
    assert read(client, conversation).status_code == 200
    assert len(model.received) == 1  # só a do POST


def test_reading_a_conversation_with_no_saved_step_is_empty(client, alice):
    """O pedido rebentou antes do primeiro passo: há checkpoint, mas sem mensagens."""
    # Importado aqui para a linha de imports que já existia não mudar.
    from app.agent.router import thread_id_for

    conversation = uuid.uuid4()
    thread_id = thread_id_for(alice, "personal", conversation)
    saver = app.dependency_overrides[get_checkpointer]()
    config = {"configurable": {"thread_id": thread_id, "checkpoint_ns": ""}}
    saver.put(config, empty_checkpoint(), {}, {})

    response = read(client, conversation)
    assert response.status_code == 200
    assert response.json() == {"messages": []}


def test_conversation_is_read_from_postgres(client, use_model, engine):
    """Escrita e leitura com o PostgresSaver verdadeiro, cada uma com a sua pool: os
    tipos das mensagens e os pedidos de ferramenta sobrevivem à gravação."""
    use_model(FakeModel(asks(("list_tasks", DAY)), "Nada para hoje."))
    conversation = uuid.uuid4()
    url = psycopg_url(engine.url.render_as_string(hide_password=False))
    options = {"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row}

    with ConnectionPool(url, min_size=1, kwargs=options) as pool:
        writer = PostgresSaver(pool)
        writer.setup()
        app.dependency_overrides[get_checkpointer] = lambda: writer
        assert say(client, "O que tenho hoje?", conversation).status_code == 200

    with ConnectionPool(url, min_size=1, kwargs=options) as pool:
        reader = PostgresSaver(pool)
        app.dependency_overrides[get_checkpointer] = lambda: reader
        assert read(client, conversation).json() == {
            "messages": [user("O que tenho hoje?"), assistant("Nada para hoje.")]
        }
