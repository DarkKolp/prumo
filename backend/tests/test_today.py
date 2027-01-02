"""GET /today: o que aparece hoje, de todos os espaços da pessoa."""

import uuid
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock

import pytest

from app import services

TODAY = date(2027, 3, 10)  # quarta-feira
EMPTY = {"overdue": [], "tasks": [], "ending": [], "routines": []}


def ago(days):
    return TODAY - timedelta(days=days)


def at(monkeypatch, moment):
    """O relógio do endpoint passa a marcar `moment`."""

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return moment.astimezone(tz)

    monkeypatch.setattr("app.routers.tasks.datetime", Clock)


@pytest.fixture(autouse=True)
def _today(monkeypatch):
    at(monkeypatch, datetime(2027, 3, 10, 12, tzinfo=UTC))


@pytest.fixture
def bob(session):
    return services.ensure_user(session, uuid.uuid4(), "bob@example.com")


@pytest.fixture
def add(session, alice, space_id):
    def add(title, day=TODAY, space=None, time=None, tags=None):
        return services.create_task(
            session, alice.id, space or space_id, title, day, tags, time
        )

    return add


@pytest.fixture
def repeat(session, alice, space_id):
    def repeat(title, first, last, user=None, space=None):
        return services.create_repeating_tasks(
            session,
            (user or alice).id,
            space or space_id,
            title,
            first,
            list(range(7)),
            last,
        )

    return repeat


def today(client):
    response = client.get("/today")
    assert response.status_code == 200
    return response.json()


def titles(tasks):
    return [task["title"] for task in tasks]


def test_a_new_account_has_empty_lists(client):
    assert today(client) == {"day": "2027-03-10", **EMPTY}


def test_overdue_is_loose_unfinished_and_at_most_14_days_old(
    client, session, alice, space_id, add, repeat
):
    add("ontem", ago(1))
    add("ha 14", ago(14))
    add("ha 15", ago(15))
    done = add("feita", ago(1))
    services.complete_task(session, alice.id, done.id)
    repeat("repetida", ago(1), ago(1))
    routine = services.create_routine(session, alice.id, space_id, "Manhã")
    services.add_routine_step(session, alice.id, routine.id, "passo", ago(1), ago(1))

    body = today(client)

    assert titles(body["overdue"]) == ["ha 14", "ontem"]
    assert body["tasks"] == []


def test_shared_space_is_in_and_someone_elses_is_not(client, session, alice, bob, add):
    home = services.create_shared_space(session, alice.id, "Casa")
    add("minha")
    add("casa", space=home.id)
    add("casa ontem", ago(1), space=home.id)
    services.create_routine(session, alice.id, home.id, "Da casa")
    bobs = services.list_spaces(session, bob.id)[0].id
    bob_home = services.create_shared_space(session, bob.id, "Outra casa")
    for space in (bobs, bob_home.id):
        services.create_task(session, bob.id, space, "do bob", TODAY)
        services.create_task(session, bob.id, space, "do bob ontem", ago(1))
        services.create_routine(session, bob.id, space, "Do bob")

    body = today(client)

    assert titles(body["tasks"]) == ["minha", "casa"]
    assert titles(body["overdue"]) == ["casa ontem"]
    assert [r["name"] for r in body["routines"]] == ["Da casa"]


def test_routine_steps_are_only_in_routines_and_tags_come_back(
    client, session, alice, space_id, add
):
    tag = services.get_or_create_tag(session, alice.id, space_id, "estudo")
    add("com tag", tags=[tag.id])
    routine = services.create_routine(session, alice.id, space_id, "Manhã")
    services.add_routine_step(session, alice.id, routine.id, "passo", TODAY, TODAY)

    body = today(client)

    assert titles(body["tasks"]) == ["com tag"]
    assert [t["name"] for t in body["tasks"][0]["tags"]] == ["estudo"]
    [shown] = body["routines"]
    assert (shown["name"], shown["done"], shown["total"]) == ("Manhã", 0, 1)
    assert titles(shown["tasks"]) == ["passo"]


def test_every_list_is_ordered_by_day_then_hour_then_creation(client, space_id, add):
    add("sem hora 1")
    add("tarde", time=clock(18))
    add("manha 1", time=clock(8))
    add("sem hora 2")
    add("manha 2", time=clock(8))
    add("ontem", ago(1), time=clock(23))
    day = ["manha 1", "manha 2", "tarde", "sem hora 1", "sem hora 2"]

    def listed(**params):
        return titles(
            client.get("/tasks", params={"space_id": space_id, **params}).json()
        )

    assert titles(today(client)["tasks"]) == day
    assert listed(day=TODAY) == day
    assert listed(start=ago(1), end=TODAY) == ["ontem", *day]


@pytest.mark.parametrize(
    ("span", "ends_in", "shown"),
    [
        (29, 5, False),
        (30, 5, True),
        (30, 0, True),
        (30, 30, True),
        (30, 31, False),
        (30, -1, False),
    ],
)
def test_ending_limits(client, repeat, span, ends_in, shown):
    last = TODAY + timedelta(days=ends_in)
    copies = repeat("diária", last - timedelta(days=span - 1), last)

    ending = today(client)["ending"]

    assert [t["id"] for t in ending] == ([copies[-1].id] if shown else [])


def test_ending_has_one_per_series_of_my_spaces_only(client, session, bob, repeat):
    bobs = services.list_spaces(session, bob.id)[0].id
    repeat("b", ago(30), TODAY + timedelta(days=9))
    repeat("a", ago(30), TODAY + timedelta(days=3))
    repeat("do bob", ago(30), TODAY, user=bob, space=bobs)

    assert titles(today(client)["ending"]) == ["a", "b"]


@pytest.mark.parametrize(
    ("moment", "day"),
    [
        (datetime(2027, 7, 10, 23, 30, tzinfo=UTC), "2027-07-11"),  # verão: UTC+1
        (datetime(2027, 1, 10, 23, 30, tzinfo=UTC), "2027-01-10"),  # inverno: UTC+0
    ],
)
def test_the_day_is_the_one_in_lisbon(client, monkeypatch, moment, day):
    assert services.lisbon_day(moment) == date.fromisoformat(day)

    at(monkeypatch, moment)

    assert today(client)["day"] == day
