from sqlalchemy import func, select

# Pelo módulo, na altura da chamada: os testes trocam o limite em `app.services`.
from app import services
from app.models import Memory
from app.services.common import _clean, _in_space, require_member

# As memórias vão todas no prompt do agente, em cada mensagem: estes limites evitam que cresça sem fim.
MAX_MEMORY_LENGTH = 200


def list_memories(session, user_id, space_id):
    """Lista todas as memórias do espaço do user."""
    require_member(session, user_id, space_id)
    query = (
        select(Memory)
        .where(Memory.space_id == space_id)
        .order_by(Memory.created_at, Memory.id)
    )
    return session.scalars(query).all()


def create_memory(session, user_id, space_id, text):
    """Cria uma nova memória no espaço selecionado."""
    require_member(session, user_id, space_id)
    text = _clean(text)
    if text is None:
        raise ValueError("A memória não pode estar vazia.")
    if len(text) > MAX_MEMORY_LENGTH:
        raise ValueError(
            f"A memória tem de ter no máximo {MAX_MEMORY_LENGTH} caracteres."
        )
    count = session.scalar(
        select(func.count()).select_from(Memory).where(Memory.space_id == space_id)
    )
    if count >= services.MAX_MEMORIES_PER_SPACE:
        raise ValueError(
            f"Este espaço já tem {services.MAX_MEMORIES_PER_SPACE} memórias. Apaga uma antes de guardar outra."
        )
    new_memory = Memory(space_id=space_id, text=text)
    session.add(new_memory)
    session.commit()
    return new_memory


def delete_memory(session, user_id, memory_id):
    memory = _in_space(session, user_id, Memory, memory_id)
    if memory is None:
        return False
    session.delete(memory)
    session.commit()
    return True
