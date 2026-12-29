"""Os endpoints do chat: `POST /agent/{name}/messages` envia uma mensagem e
`GET /agent/{name}/conversations/{conversation_id}` lê a conversa guardada.

A página envia só a mensagem nova e o id da conversa. O histórico está no Postgres: o
LangGraph lê-o e grava-o (checkpoint.py). Cada mensagem enviada fica num trace do Langfuse.
"""

import uuid
from pathlib import Path
from typing import Literal

import openai
from fastapi import APIRouter, Depends, HTTPException
from langchain_core.messages import AIMessage, HumanMessage
from langfuse import propagate_attributes
from langfuse.langchain import CallbackHandler
from langgraph.errors import GraphRecursionError
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent import loop
from app.agent.checkpoint import checkpointer
from app.agent.config import load_agents
from app.agent.graph import build_graph
from app.agent.llm import langfuse
from app.auth import current_user
from app.config import settings
from app.db import get_session
from app.models import User

# Lido no arranque: uma config inválida impede a app de arrancar (fail fast).
AGENTS = load_agents(Path(__file__).parent / "agents.toml")

router = APIRouter(prefix="/agent")


def get_checkpointer():
    """Uma dependência, como o get_session: os testes trocam-na por um em memória."""
    return checkpointer


class NewMessage(BaseModel):
    conversation_id: uuid.UUID
    message: str = Field(min_length=1, max_length=4000)


class Reply(BaseModel):
    reply: str


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class Conversation(BaseModel):
    messages: list[Message]


def thread_id_for(user: User, name: str, conversation_id: uuid.UUID) -> str:
    """O user.id vem do login, nunca da página: mesmo sabendo o id de uma conversa,
    ninguém abre a de outra pessoa."""
    return f"{user.id}:{name}:{conversation_id}"


@router.post("/{name}/messages", response_model=Reply)
def send_message(
    name: str,
    body: NewMessage,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
    checkpointer=Depends(get_checkpointer),
):
    agent = AGENTS.get(name)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agente não encontrado")
    if not settings.openrouter_api_key:
        raise HTTPException(status_code=503, detail="Agente por configurar")

    thread_id = thread_id_for(user, name, body.conversation_id)
    # Um trace por mensagem. O user_id é o UUID do Supabase (sem email nem nome).
    with langfuse.start_as_current_observation(
        name=f"agent:{name}", as_type="agent", input=body.message
    ) as trace:
        # trace_name também nas chamadas ao modelo lá dentro: sem isto o painel
        # do Langfuse conta-as como "Unknown".
        with propagate_attributes(
            user_id=str(user.id), tags=[name], trace_name=f"agent:{name}"
        ):
            try:
                graph = build_graph(agent, session, user, checkpointer)
                config = {
                    "configurable": {"thread_id": thread_id},
                    "recursion_limit": 10,
                    # Uma ferramenta de cada vez: usam todas a mesma sessão da base, que não
                    # pode ser usada por várias threads ao mesmo tempo.
                    "max_concurrency": 1,
                    "callbacks": [CallbackHandler()],
                }
                result = graph.invoke(
                    {"messages": [{"role": "user", "content": body.message}]},
                    config=config,
                )
                reply = result["messages"][-1].content or loop.GAVE_UP
            except openai.APIError as error:
                raise HTTPException(
                    status_code=502, detail=f"O modelo não respondeu: {error.message}"
                )
            except GraphRecursionError:
                reply = loop.GAVE_UP
        trace.update(output=reply)
    return {"reply": reply}


@router.get("/{name}/conversations/{conversation_id}", response_model=Conversation)
def read_conversation(
    name: str,
    conversation_id: uuid.UUID,
    user: User = Depends(current_user),
    checkpointer=Depends(get_checkpointer),
):
    if name not in AGENTS:
        raise HTTPException(status_code=404, detail="Agente não encontrado")
    thread_id = thread_id_for(user, name, conversation_id)
    saved = checkpointer.get_tuple({"configurable": {"thread_id": thread_id}})
    if saved is None:
        raise HTTPException(status_code=404, detail="Conversa não encontrada")

    messages = []
    # Sem "messages" se o pedido rebentou antes de o primeiro passo ficar gravado.
    for message in saved.checkpoint["channel_values"].get("messages", []):
        if isinstance(message, HumanMessage):
            role = "user"
        # O texto que acompanha um pedido de ferramenta nunca chegou à página.
        elif isinstance(message, AIMessage) and not message.tool_calls:
            role = "assistant"
        else:
            continue
        if message.text:
            messages.append({"role": role, "content": message.text})
    return {"messages": messages}
