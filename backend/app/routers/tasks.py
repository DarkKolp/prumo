from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app import services
from app.auth import current_user
from app.db import get_session
from app.models import User
from app.routers.common import found
from app.schemas import TagCreate, TagOut, TaskCreate, TaskOut, TaskRepeat, TaskUpdate
from app.services import Scope

router = APIRouter()


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(
    body: TaskCreate,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return services.create_task(
        session, user.id, body.space_id, body.title, body.day, body.tag_ids, body.time
    )


@router.post("/tasks/repeat", response_model=list[TaskOut], status_code=201)
def create_repeating_tasks(
    body: TaskRepeat,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return services.create_repeating_tasks(
        session,
        user.id,
        body.space_id,
        body.title,
        body.day,
        body.weekdays,
        body.until,
        body.tag_ids,
        body.time,
    )


@router.get("/tasks", response_model=list[TaskOut])
def list_tasks(
    space_id: int,
    day: date | None = None,
    start: date | None = None,
    end: date | None = None,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    if day is not None:
        return services.list_tasks_by_day(session, user.id, space_id, day)
    if start is not None and end is not None:
        return services.list_tasks_between(session, user.id, space_id, start, end)
    raise HTTPException(status_code=422, detail="Use 'day', or both 'start' and 'end'")


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(
    task_id: int,
    body: TaskUpdate,
    scope: Scope = "one",
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    task = services.update_task(
        session, user.id, task_id, scope=scope, **body.model_dump(exclude_unset=True)
    )
    return found(task, "Task not found")


@router.delete("/tasks/{task_id}", status_code=204)
def delete_task(
    task_id: int,
    scope: Scope = "one",
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    if not services.delete_task(session, user.id, task_id, scope):
        raise HTTPException(status_code=404, detail="Task not found")


@router.post("/tasks/{task_id}/complete", response_model=TaskOut)
def complete_task(
    task_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    task = services.complete_task(session, user.id, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.post("/tasks/{task_id}/move-to-tomorrow", response_model=TaskOut)
def move_task_to_tomorrow(
    task_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    task = services.move_to_tomorrow(session, user.id, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.get("/tags", response_model=list[TagOut])
def list_tags(
    space_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return services.list_tags(session, user.id, space_id)


@router.post("/tags", response_model=TagOut, status_code=201)
def create_tag(
    body: TagCreate,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return services.get_or_create_tag(
        session, user.id, body.space_id, body.name, body.description
    )
