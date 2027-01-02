from zoneinfo import ZoneInfo

from app.models import SpaceMember

# Maior intervalo que se pode listar de uma vez (a página pede no máximo um mês ou uma semana).
MAX_RANGE_DAYS = 400

# Valor por omissão de um parâmetro que aceita None com significado ("apagar a hora").
# Com ele distingue-se "não mexer" (não enviado) de "pôr a None" (enviado vazio).
UNSET = object()


class NotMemberError(Exception):
    """A pessoa não é membro do espaço."""


def lisbon_day(moment):
    """O dia em Lisboa num instante com fuso (o servidor pode estar noutro)."""
    return moment.astimezone(ZoneInfo("Europe/Lisbon")).date()


def _check_range(start, end):
    if end < start:
        raise ValueError("'end' must not be before 'start'")
    if (end - start).days > MAX_RANGE_DAYS:
        raise ValueError(f"A range can span at most {MAX_RANGE_DAYS} days")


def require_member(session, user_id, space_id):
    """A regra de acesso, num só sítio: todas as funções abaixo passam por aqui."""
    if session.get(SpaceMember, (space_id, user_id)) is None:
        raise NotMemberError("Not found")


def _in_space(session, user_id, model, object_id):
    """O objeto, se existir e a pessoa o puder ver (None se não existir)."""
    item = session.get(model, object_id)
    if item is not None:
        require_member(session, user_id, item.space_id)
    return item


def _clean(text):
    """Texto opcional: sem espaços à volta, e None em vez de vazio."""
    text = (text or "").strip()
    return text or None
