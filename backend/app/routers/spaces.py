import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import services
from app.auth import current_user
from app.db import get_session
from app.models import User
from app.routers.common import found
from app.schemas import MemberAdd, MemberOut, SpaceCreate, SpaceOut

router = APIRouter()


@router.get("/spaces", response_model=list[SpaceOut])
def list_spaces(
    user: User = Depends(current_user), session: Session = Depends(get_session)
):
    return services.list_spaces(session, user.id)


@router.post("/spaces", response_model=SpaceOut, status_code=201)
def create_space(
    body: SpaceCreate,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return services.create_shared_space(session, user.id, body.name)


@router.get("/spaces/{space_id}/members", response_model=list[MemberOut])
def list_members(
    space_id: int,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return services.list_members(session, user.id, space_id)


@router.post("/spaces/{space_id}/members", response_model=MemberOut, status_code=201)
def add_member(
    space_id: int,
    body: MemberAdd,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    return services.add_member(session, user.id, space_id, body.email)


@router.delete("/spaces/{space_id}/members/{member_id}", status_code=204)
def remove_member(
    space_id: int,
    member_id: uuid.UUID,
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
):
    found(services.remove_member(session, user.id, space_id, member_id))
