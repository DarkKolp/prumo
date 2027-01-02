"""O ecrã "Hoje": o que há num dia, em todos os espaços da pessoa."""

from datetime import timedelta

from sqlalchemy import Integer, func, select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import selectinload

from app.models import SpaceMember, Task
from app.services.routines import list_routines
from app.services.tasks import TASK_ORDER

OVERDUE_DAYS = 14  # quantos dias para trás ainda se mostra o que ficou por fazer
ENDING_DAYS = 30  # "acaba em breve": nos próximos 30 dias, se durar 30 ou mais


def list_today(session, user_id, day):
    # Os espaços vêm da própria pertença: nenhuma consulta sai deles.
    space_ids = session.scalars(
        select(SpaceMember.space_id)
        .where(SpaceMember.user_id == user_id)
        .order_by(SpaceMember.space_id)
    ).all()

    def tasks_where(*conditions):
        query = (
            select(Task)
            .where(Task.space_id.in_(space_ids), *conditions)
            .options(selectinload(Task.tags))
            .order_by(*TASK_ORDER)
        )
        return session.scalars(query).all()

    first, last = func.min(Task.day), func.max(Task.day)
    ending_series = (
        select(Task.series_id)
        .where(Task.space_id.in_(space_ids), Task.series_id.is_not(None))
        .group_by(Task.series_id)
        .having(
            # No Postgres, data menos data é um número de dias.
            last.op("-", return_type=Integer)(first) + 1 >= ENDING_DAYS,
            last.between(day, day + timedelta(days=ENDING_DAYS)),
        )
    )
    last_copies = (
        select(Task.id)
        .where(Task.series_id.in_(ending_series))
        .order_by(Task.series_id, Task.day.desc(), Task.id.desc())
        .ext(distinct_on(Task.series_id))
    )

    return {
        "day": day,
        "overdue": tasks_where(
            Task.done.is_(False),
            Task.series_id.is_(None),
            Task.routine_id.is_(None),
            Task.day >= day - timedelta(days=OVERDUE_DAYS),
            Task.day < day,
        ),
        "tasks": tasks_where(Task.day == day, Task.routine_id.is_(None)),
        "ending": tasks_where(Task.id.in_(last_copies)),
        "routines": [
            routine
            for space_id in space_ids
            for routine in list_routines(session, user_id, space_id, day)
        ],
    }
