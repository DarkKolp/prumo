from sqlalchemy import exists, select

from app.models import Space, SpaceMember, User
from app.services.common import require_member


def _require_shared(session, user_id, space_id):
    """Só um membro mexe nos membros, e o espaço "Pessoal" é sempre de uma pessoa."""
    require_member(session, user_id, space_id)
    if session.get(Space, space_id).kind != "shared":
        raise ValueError("O espaço Pessoal é privado.")


def _join(session, user_id, space):
    session.add(space)
    session.flush()  # dá um id ao espaço, se for novo
    session.add(SpaceMember(space_id=space.id, user_id=user_id))


def ensure_user(session, user_id, email):
    """Cria a pessoa e o seu espaço "Pessoal" no primeiro pedido.
    Não pede permissões: o JWT já foi verificado."""
    user = session.get(User, user_id)
    if user is not None:
        return user
    user = User(id=user_id, email=email.lower() if email else None)
    session.add(user)
    session.flush()
    # A migração deixa as tarefas antigas num espaço "Pessoal" sem dono:
    # a primeira pessoa a entrar fica com ele.
    orphan = session.scalar(
        select(Space)
        .where(
            Space.kind == "personal",
            ~exists().where(SpaceMember.space_id == Space.id),
        )
        .limit(1)
        .with_for_update()
    )
    _join(session, user_id, orphan or Space(name="Pessoal", kind="personal"))
    session.commit()
    return user


def list_spaces(session, user_id):
    query = (
        select(Space)
        .join(SpaceMember, SpaceMember.space_id == Space.id)
        .where(SpaceMember.user_id == user_id)
        .order_by(Space.kind, Space.id)  # "personal" antes de "shared"
    )
    return session.scalars(query).all()


def create_shared_space(session, user_id, name):
    space = Space(name=name.strip(), kind="shared")
    _join(session, user_id, space)
    session.commit()
    return space


def list_members(session, user_id, space_id):
    require_member(session, user_id, space_id)
    query = (
        select(User)
        .join(SpaceMember, SpaceMember.user_id == User.id)
        .where(SpaceMember.space_id == space_id)
        .order_by(User.email)
    )
    return session.scalars(query).all()


def add_member(session, user_id, space_id, email):
    _require_shared(session, user_id, space_id)
    person = session.scalar(select(User).where(User.email == email.strip().lower()))
    if person is None:
        raise ValueError(
            "Ninguém com esse email. Essa pessoa tem de entrar na app primeiro."
        )
    if session.get(SpaceMember, (space_id, person.id)) is None:
        session.add(SpaceMember(space_id=space_id, user_id=person.id))
        session.commit()
    return person


def remove_member(session, user_id, space_id, member_id):
    """Tirar outra pessoa ou sair. Devolve False se não era membro."""
    _require_shared(session, user_id, space_id)
    membership = session.get(SpaceMember, (space_id, member_id))
    if membership is None:
        return False
    # Um espaço sem ninguém ficava com tarefas que nunca mais ninguém via.
    if len(list_members(session, user_id, space_id)) == 1:
        raise ValueError("És a única pessoa neste espaço: não podes sair.")
    session.delete(membership)
    session.commit()
    return True
