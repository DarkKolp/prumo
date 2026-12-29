from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload

from app.models import Routine, RoutineCount, Task
from app.services.common import UNSET, require_member
from app.services.tasks import create_repeating_tasks

PERIODS = ("day", "week")


def monday_of(day):
    return day - timedelta(days=day.weekday())


@dataclass
class DayProgress:
    day: date
    done: int
    total: int


@dataclass
class RoutineProgress:
    """Uma rotina com o progresso de um período. É o que a página e o agente leem."""

    id: int
    space_id: int
    name: str
    period: str
    target: int | None
    unit: str | None
    step: int
    done: int  # tarefas feitas no período, ou contagem do dia (hábito)
    total: int  # tarefas no período, ou meta do dia (hábito)
    tasks: list = field(default_factory=list)  # passos do período (vazio num hábito)
    week: list = field(default_factory=list)  # DayProgress de segunda a domingo

    @property
    def complete(self):
        return self.total > 0 and self.done >= self.total


def _routine_for(session, user_id, routine_id):
    routine = session.get(Routine, routine_id)
    if routine is not None:
        require_member(session, user_id, routine.space_id)
    return routine


def _has_steps(session, routine_id):
    return session.scalar(select(exists().where(Task.routine_id == routine_id)))


def create_routine(
    session, user_id, space_id, name, period="day", target=None, unit=None, step=1
):
    """Uma rotina de tarefas (sem `target`) ou um hábito (com `target`, conta por dia)."""
    require_member(session, user_id, space_id)
    if period not in PERIODS:
        raise ValueError(f"period must be one of {PERIODS}")
    if target is not None and period != "day":
        raise ValueError("Um hábito conta por dia: o período tem de ser 'day'.")
    routine = Routine(
        space_id=space_id,
        name=name.strip(),
        period=period,
        target=target,
        unit=unit,
        step=step,
    )
    session.add(routine)
    session.commit()
    return routine


def update_routine(
    session, user_id, routine_id, *, name=None, target=UNSET, unit=UNSET, step=None
):
    """Muda o nome, a meta, a unidade ou o passo do "+". Devolve None se não existir."""
    routine = _routine_for(session, user_id, routine_id)
    if routine is None:
        return None
    if target is not UNSET and target is not None:
        if routine.period != "day":
            raise ValueError("Um hábito conta por dia: o período tem de ser 'day'.")
        if routine.target is None and _has_steps(session, routine.id):
            raise ValueError("Esta rotina tem tarefas: não pode passar a hábito.")
    if name is not None:
        routine.name = name.strip()
    if target is not UNSET:
        routine.target = target
    if unit is not UNSET:
        routine.unit = unit
    if step is not None:
        routine.step = step
    session.commit()
    return routine


def delete_routine(session, user_id, routine_id):
    """Apaga a rotina, os passos (tarefas) e as contagens. False se não existir."""
    routine = _routine_for(session, user_id, routine_id)
    if routine is None:
        return False
    session.delete(routine)
    session.commit()
    return True


def add_routine_step(
    session, user_id, routine_id, title, day, until, weekdays=None, time=None
):
    """Junta um passo à rotina: uma tarefa por dia (rotina diária) ou por semana
    (rotina semanal, no dia da semana de `day`), de `day` até `until`.
    Devolve as tarefas criadas, ou None se a rotina não existir."""
    routine = _routine_for(session, user_id, routine_id)
    if routine is None:
        return None
    if routine.target is not None:
        raise ValueError("Um hábito não tem tarefas: conta-se com o '+'.")
    if weekdays is None:
        weekdays = list(range(7)) if routine.period == "day" else [day.weekday()]
    return create_repeating_tasks(
        session,
        user_id,
        routine.space_id,
        title,
        day,
        weekdays,
        until,
        time=time,
        routine_id=routine.id,
    )


def list_routines(session, user_id, space_id, day):
    """As rotinas do espaço com o progresso do dia `day` (ou da semana dele, numa
    rotina semanal), mais o progresso de cada dia dessa semana."""
    require_member(session, user_id, space_id)
    routines = session.scalars(
        select(Routine).where(Routine.space_id == space_id).order_by(Routine.id)
    ).all()
    if not routines:
        return []

    monday = monday_of(day)
    week = [monday + timedelta(days=i) for i in range(7)]
    ids = [routine.id for routine in routines]
    tasks = session.scalars(
        select(Task)
        .where(Task.routine_id.in_(ids), Task.day >= week[0], Task.day <= week[-1])
        .options(selectinload(Task.tags))
        .order_by(Task.day, Task.time.nulls_last(), Task.id)
    ).all()
    counts = {
        (c.routine_id, c.day): c.count
        for c in session.scalars(
            select(RoutineCount).where(
                RoutineCount.routine_id.in_(ids),
                RoutineCount.day >= week[0],
                RoutineCount.day <= week[-1],
            )
        )
    }

    result = []
    for routine in routines:
        if routine.target is not None:  # hábito
            days = [
                DayProgress(d, counts.get((routine.id, d), 0), routine.target)
                for d in week
            ]
            done, total, period_tasks = (
                counts.get((routine.id, day), 0),
                routine.target,
                [],
            )
        else:
            own = [task for task in tasks if task.routine_id == routine.id]
            days = [
                DayProgress(
                    d,
                    sum(task.done for task in own if task.day == d),
                    sum(task.day == d for task in own),
                )
                for d in week
            ]
            period_tasks = (
                own if routine.period == "week" else [t for t in own if t.day == day]
            )
            done, total = sum(task.done for task in period_tasks), len(period_tasks)
        result.append(
            RoutineProgress(
                id=routine.id,
                space_id=routine.space_id,
                name=routine.name,
                period=routine.period,
                target=routine.target,
                unit=routine.unit,
                step=routine.step,
                done=done,
                total=total,
                tasks=period_tasks,
                week=days,
            )
        )
    return result


def add_to_count(session, user_id, routine_id, day, delta):
    """Soma `delta` (pode ser negativo) à contagem do hábito nesse dia, sem descer de 0.
    Devolve a contagem nova, ou None se a rotina não existir."""
    routine = _routine_for(session, user_id, routine_id)
    if routine is None:
        return None
    if routine.target is None:
        raise ValueError("Só os hábitos têm contagem.")
    # Um só comando no Postgres: cria a linha ou soma à que existe. Se duas pessoas
    # tocarem no "+" ao mesmo tempo, nenhuma das somas se perde.
    statement = (
        insert(RoutineCount)
        .values(routine_id=routine.id, day=day, count=max(delta, 0))
        .on_conflict_do_update(
            index_elements=[RoutineCount.routine_id, RoutineCount.day],
            set_={"count": func.greatest(RoutineCount.count + delta, 0)},
        )
        .returning(RoutineCount.count)
    )
    count = session.scalar(statement)
    session.commit()
    return count
