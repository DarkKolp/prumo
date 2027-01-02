"""Ver e mudar a repetição de uma tarefa, e o limite de 366 dias."""

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from datetime import time as clock

import pytest
from sqlalchemy import event, select, text
from sqlalchemy.orm import sessionmaker

from app import services
from app.models import Task

MONDAY = date(2027, 3, 1)


def march(*days):
    return [date(2027, 3, d) for d in days]


@pytest.fixture
def series(session, alice, space_id):
    """Segundas e quartas: 1, 3, 8 e 10 de março."""
    return services.create_repeating_tasks(
        session, alice.id, space_id, "Treino", MONDAY, [0, 2], date(2027, 3, 14)
    )


def rows(session):
    session.expire_all()
    return [
        (t.id, t.day, t.title, t.done)
        for t in session.scalars(select(Task).order_by(Task.day, Task.id))
    ]


def put(client, task, weekdays, until):
    return client.put(
        f"/tasks/{task.id}/repetition",
        json={"weekdays": weekdays, "until": str(until)},
    )


def days_of(response):
    assert response.status_code == 200, response.text
    return [date.fromisoformat(t["day"]) for t in response.json()]


def test_changing_days_keeps_done_and_earlier_copies(client, session, alice, series):
    for task in (series[1], series[3]):  # 3 (antes) e 10 (à frente) ficam feitas
        services.complete_task(session, alice.id, task.id)
    before = rows(session)

    created = put(client, series[2], [1, 3], date(2027, 3, 18))

    assert days_of(created) == march(9, 11, 16, 18)
    after = rows(session)
    assert [r[1] for r in after] == march(1, 3, 9, 10, 11, 16, 18)
    # 1, 3 e 10 são as mesmas linhas; a 8, por fazer, saiu.
    assert after[:2] == before[:2]
    assert before[3] in after


def test_a_done_day_gets_no_second_copy(client, session, alice, series):
    services.complete_task(session, alice.id, series[3].id)

    created = put(client, series[2], [2], date(2027, 3, 17))

    assert days_of(created) == march(17)
    assert [r[1] for r in rows(session)] == march(1, 3, 10, 17)


def test_every_day_already_done_creates_nothing(client, session, alice, series):
    for task in series[2:]:
        services.complete_task(session, alice.id, task.id)
    before = rows(session)

    assert days_of(put(client, series[2], [0, 2], date(2027, 3, 10))) == []
    assert rows(session) == before


def test_new_copies_inherit_from_this_task(client, session, alice, space_id):
    routine = services.create_routine(session, alice.id, space_id, "Manhã")
    first, second = services.add_routine_step(
        session,
        alice.id,
        routine.id,
        "Antigo",
        MONDAY,
        date(2027, 3, 2),
        time=clock(7, 30),
    )
    tag = services.get_or_create_tag(session, alice.id, space_id, "saúde")
    services.update_task(session, alice.id, second.id, title="Novo", tag_ids=[tag.id])
    series_id, routine_id = first.series_id, routine.id

    created = put(client, second, [2], date(2027, 3, 3)).json()

    [copy] = created
    assert (copy["title"], copy["time"], copy["done"]) == ("Novo", "07:30:00", False)
    assert (copy["series_id"], copy["routine_id"]) == (series_id, routine_id)
    assert copy["space_id"] == space_id
    assert [t["name"] for t in copy["tags"]] == ["saúde"]


@pytest.mark.parametrize(
    ("index", "until", "expected"),
    [
        (3, 17, march(1, 3, 8, 10, 15, 17)),  # prolongar a partir da última
        (0, 3, march(1, 3)),  # encurtar
    ],
    ids=["extend", "shorten"],
)
def test_extend_and_shorten(client, session, series, index, until, expected):
    assert put(client, series[index], [0, 2], date(2027, 3, until)).status_code == 200
    assert [r[1] for r in rows(session)] == expected


@pytest.mark.parametrize(
    ("weekdays", "until"),
    [
        ([0], date(2027, 3, 7)),  # antes do dia da tarefa (8)
        ([0], date(2027, 3, 8) + timedelta(days=366)),  # 367 dias
        ([], date(2027, 3, 20)),
        ([7], date(2027, 3, 20)),
        ([-1], date(2027, 3, 20)),
        ([6], date(2027, 3, 12)),  # nenhum domingo de 8 a 12
    ],
    ids=["before", "367-days", "empty", "seven", "negative", "no-day"],
)
def test_an_invalid_change_changes_nothing(client, session, series, weekdays, until):
    before = rows(session)

    assert put(client, series[2], weekdays, until).status_code == 422
    assert rows(session) == before


def test_a_task_that_does_not_repeat_answers_422(client, session, alice, space_id):
    task = services.create_task(session, alice.id, space_id, "Solta", MONDAY)
    before = rows(session)

    assert client.get(f"/tasks/{task.id}/repetition").status_code == 422
    assert put(client, task, [0], MONDAY).status_code == 422
    assert rows(session) == before


def test_missing_or_someone_elses_task_answers_404(client, session, series):
    bob = services.ensure_user(session, uuid.uuid4(), "bob@example.com")
    bobs = services.list_spaces(session, bob.id)[0].id
    theirs = services.create_repeating_tasks(
        session, bob.id, bobs, "Do bob", MONDAY, [0], MONDAY
    )[0]
    before = rows(session)

    for task_id in (theirs.id, 9999):
        url = f"/tasks/{task_id}/repetition"
        assert client.get(url).status_code == 404
        body = {"weekdays": [1], "until": "2027-03-20"}
        assert client.put(url, json=body).status_code == 404
    assert rows(session) == before


def test_repetition_shows_the_weekdays_of_the_last_week(client, series):
    url = f"/tasks/{series[0].id}/repetition"
    assert client.get(url).json() == {"weekdays": [0, 2], "until": "2027-03-10"}

    # As de 1 e 3 (seg, qua) ficam, mas já não são da última semana.
    assert put(client, series[2], [1, 3], date(2027, 3, 18)).status_code == 200

    assert client.get(url).json() == {"weekdays": [1, 3], "until": "2027-03-18"}


@pytest.mark.parametrize(("span", "ok"), [(366, True), (367, False)])
def test_a_series_spans_at_most_366_days(client, session, space_id, series, span, ok):
    until = str(MONDAY + timedelta(days=span - 1))
    routine = client.post(
        "/routines", json={"space_id": space_id, "name": "Manhã"}
    ).json()
    new = {"title": "X", "day": str(MONDAY), "until": until}

    statuses = [
        put(client, series[0], [0], until).status_code,
        client.post(
            "/tasks/repeat", json={**new, "space_id": space_id, "weekdays": [0]}
        ).status_code,
        client.post(f"/routines/{routine['id']}/steps", json=new).status_code,
    ]

    assert statuses == ([200, 201, 201] if ok else [422, 422, 422])


def test_an_error_while_writing_changes_nothing(engine, session, alice, series):
    before = rows(session)
    user_id, task_id = alice.id, series[0].id
    session.commit()
    inserted = []

    def fail_on_third(mapper, connection, target):
        inserted.append(target.day)
        if len(inserted) == 3:
            raise RuntimeError("falha a meio")

    event.listen(Task, "before_insert", fail_on_third)
    try:
        # Sessão própria: fechar sem commit é o que o get_session faz num pedido.
        with (
            sessionmaker(bind=engine)() as request,
            pytest.raises(RuntimeError, match="falha a meio"),
        ):
            services.set_repetition(
                request, user_id, task_id, [1, 3], date(2027, 3, 18)
            )
    finally:
        event.remove(Task, "before_insert", fail_on_third)

    assert rows(session) == before


@pytest.mark.parametrize("anchor_done", [True, False], ids=["done", "not-done"])
def test_two_changes_at_once_do_not_duplicate_days(
    engine, session, alice, series, anchor_done
):
    if anchor_done:  # a tarefa do pedido sobrevive: o segundo pedido também escreve
        services.complete_task(session, alice.id, series[0].id)
    user_id, task_id = alice.id, series[0].id
    session.commit()
    make = sessionmaker(bind=engine)
    written, release = threading.Event(), threading.Event()

    def change(hold):
        with make() as request:
            if hold:  # o primeiro para antes do commit, já com tudo apagado

                @event.listens_for(request, "before_commit")
                def wait(_):
                    written.set()
                    assert release.wait(10)

            services.set_repetition(
                request, user_id, task_id, [1, 3], date(2027, 3, 11)
            )

    def someone_is_waiting_for_a_lock():
        with engine.connect() as conn:
            return conn.scalar(
                text(
                    "select count(*) from pg_stat_activity where datname ="
                    " current_database() and wait_event_type = 'Lock'"
                )
            )

    with ThreadPoolExecutor() as pool:
        first = pool.submit(change, True)
        assert written.wait(10)
        second = pool.submit(change, False)
        # O primeiro só acaba depois de o segundo estar mesmo parado à espera dele.
        deadline = time.monotonic() + 10
        while not someone_is_waiting_for_a_lock():
            assert not second.done() and time.monotonic() < deadline
            time.sleep(0.01)
        release.set()
        first.result(10)
        second.result(10)

    new = march(2, 4, 9, 11)
    assert [r[1] for r in rows(session)] == ([MONDAY, *new] if anchor_done else new)
