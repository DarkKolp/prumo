from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import services
from app.auth import current_user
from app.db import get_session
from app.models import User
from app.routers.common import found
from app.schemas import (
    CountChange,
    CountOut,
    RoutineCreate,
    RoutineOut,
    RoutineSaved,
    RoutineStepCreate,
    RoutineUpdate,
    TaskOut,
)

router = APIRouter()


@router.get("/routines", response_model=list[RoutineOut])
def list_routines(
    space_id: int,
    day: date,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    """As rotinas com o progresso de `day` (ou da semana dele, nas semanais)."""
    return services.list_routines(session, user.id, space_id, day)


@router.post("/routines", response_model=RoutineSaved, status_code=201)
def create_routine(
    body: RoutineCreate,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return services.create_routine(session, user.id, **body.model_dump())


@router.patch("/routines/{routine_id}", response_model=RoutineSaved)
def update_routine(
    routine_id: int,
    body: RoutineUpdate,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    routine = services.update_routine(
        session, user.id, routine_id, **body.model_dump(exclude_unset=True)
    )
    return found(routine, "Routine not found")


@router.delete("/routines/{routine_id}", status_code=204)
def delete_routine(
    routine_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    found(services.delete_routine(session, user.id, routine_id), "Routine not found")


@router.post(
    "/routines/{routine_id}/steps", response_model=list[TaskOut], status_code=201
)
def add_routine_step(
    routine_id: int,
    body: RoutineStepCreate,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    tasks = services.add_routine_step(session, user.id, routine_id, **body.model_dump())
    return found(tasks, "Routine not found")


@router.post("/routines/{routine_id}/count", response_model=CountOut)
def change_count(
    routine_id: int,
    body: CountChange,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    count = services.add_to_count(session, user.id, routine_id, body.day, body.delta)
    return {"day": body.day, "count": found(count, "Routine not found")}
