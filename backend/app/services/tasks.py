import uuid
from datetime import timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models import Tag, Task
from app.services.common import UNSET, _check_range, require_member

MAX_REPEAT_DAYS = 366

# "one": só esta tarefa. "following": esta e as seguintes da mesma série (repetição).
Scope = Literal["one", "following"]
SCOPES = ("one", "following")


class UnknownTagError(ValueError):
    """Foi pedida uma tag que não existe."""


def _task_for(session, user_id, task_id):
    """A tarefa, se existir e a pessoa a puder ver (None se não existir)."""
    task = session.get(Task, task_id)
    if task is not None:
        require_member(session, user_id, task.space_id)
    return task


def _tags_from_ids(session, space_id, tag_ids):
    ids = set(tag_ids or [])
    if not ids:
        return []
    # Só tags deste espaço: não se pode colar numa tarefa a tag de outra pessoa.
    tags = list(
        session.scalars(select(Tag).where(Tag.id.in_(ids), Tag.space_id == space_id))
    )
    if len(tags) != len(ids):
        raise UnknownTagError("Unknown tag id")
    return tags


def _series_targets(session, task, scope):
    """A própria tarefa, ou (scope 'following') ela e as seguintes da mesma série."""
    if scope not in SCOPES:
        raise ValueError(f"scope must be one of {SCOPES}")
    if scope == "following" and task.series_id:
        return list(
            session.scalars(
                select(Task).where(
                    Task.series_id == task.series_id, Task.day >= task.day
                )
            )
        )
    return [task]


# ---------- tarefas ----------


def create_task(session, user_id, space_id, title, day, tag_ids=None, time=None):
    require_member(session, user_id, space_id)
    task = Task(
        space_id=space_id,
        title=title,
        day=day,
        time=time,
        tags=_tags_from_ids(session, space_id, tag_ids),
    )
    session.add(task)
    session.commit()
    return task


def create_repeating_tasks(
    session,
    user_id,
    space_id,
    title,
    day,
    weekdays,
    until,
    tag_ids=None,
    time=None,
    routine_id=None,
):
    """Cria uma tarefa por cada dia entre `day` e `until` cujo dia da semana esteja
    em `weekdays` (0 = segunda ... 6 = domingo). Ficam todas com o mesmo series_id.
    `routine_id` é usado por `add_routine_step`: as cópias ficam passos dessa rotina."""
    require_member(session, user_id, space_id)
    if until < day:
        raise ValueError("'until' must not be before 'day'")
    if (until - day).days > MAX_REPEAT_DAYS:
        raise ValueError(f"A series can span at most {MAX_REPEAT_DAYS} days")
    if not weekdays or any(w not in range(7) for w in weekdays):
        raise ValueError("weekdays must be numbers from 0 (Monday) to 6 (Sunday)")

    tags = _tags_from_ids(session, space_id, tag_ids)
    series_id = uuid.uuid4().hex
    tasks = []
    current = day
    while current <= until:
        if current.weekday() in weekdays:
            tasks.append(
                Task(
                    space_id=space_id,
                    title=title,
                    day=current,
                    time=time,
                    series_id=series_id,
                    routine_id=routine_id,
                    tags=list(tags),
                )
            )
        current += timedelta(days=1)
    if not tasks:
        raise ValueError("No day in the range matches the chosen weekdays")

    session.add_all(tasks)
    session.commit()
    return tasks


def list_tasks_by_day(session, user_id, space_id, day):
    require_member(session, user_id, space_id)
    tasks = (
        select(Task)
        .where(Task.space_id == space_id, Task.day == day)
        .options(selectinload(Task.tags))
        .order_by(Task.id)
    )
    result = session.scalars(tasks)
    return result.all()


def list_tasks_between(session, user_id, space_id, start, end):
    """Todas as tarefas de `start` a `end`, inclusive (para a semana e o calendário)."""
    require_member(session, user_id, space_id)
    _check_range(start, end)
    tasks = (
        select(Task)
        .where(Task.space_id == space_id, Task.day >= start, Task.day <= end)
        .options(selectinload(Task.tags))
        .order_by(Task.day, Task.id)
    )
    return session.scalars(tasks).all()


def update_task(
    session,
    user_id,
    task_id,
    *,
    title=None,
    day=None,
    done=None,
    tag_ids=None,
    time=UNSET,
    scope="one",
):
    """Altera os campos recebidos (None = não mexer; na hora, None apaga-a e UNSET
    não mexe). Com scope 'following', o título, a hora e as tags aplicam-se também às
    tarefas seguintes da série; o dia e o estado só a esta."""
    task = _task_for(session, user_id, task_id)
    if task is None:
        return None
    tags = None if tag_ids is None else _tags_from_ids(session, task.space_id, tag_ids)

    for target in _series_targets(session, task, scope):
        if title is not None:
            target.title = title
        if tags is not None:
            target.tags = list(tags)
        if time is not UNSET:
            target.time = time
    if day is not None:
        task.day = day
    if done is not None:
        task.done = done
    session.commit()
    return task


def delete_task(session, user_id, task_id, scope="one"):
    """Devolve False se a tarefa não existe."""
    task = _task_for(session, user_id, task_id)
    if task is None:
        return False
    for target in _series_targets(session, task, scope):
        session.delete(target)
    session.commit()
    return True


def complete_task(session, user_id, task_id):
    task = _task_for(session, user_id, task_id)
    if task is None:
        return None
    task.done = True
    session.commit()
    return task


def move_to_tomorrow(session, user_id, task_id):
    # "Amanhã" é relativo ao dia da própria tarefa: 2026-12-11 passa a 2026-12-12.
    task = _task_for(session, user_id, task_id)
    if task is None:
        return None
    task.day = task.day + timedelta(days=1)
    session.commit()
    return task


# ---------- tags ----------


def get_or_create_tag(session, user_id, space_id, name, description=None):
    require_member(session, user_id, space_id)
    name = name.strip().lower()  # "Estudo" e "estudo" são a mesma tag
    tag = session.scalar(select(Tag).where(Tag.space_id == space_id, Tag.name == name))
    if tag is None:
        tag = Tag(space_id=space_id, name=name, description=description)
        session.add(tag)
        session.commit()
    return tag


def list_tags(session, user_id, space_id):
    require_member(session, user_id, space_id)
    query = select(Tag).where(Tag.space_id == space_id).order_by(Tag.name)
    return session.scalars(query).all()
