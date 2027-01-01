"""Ensaia as migrações numa cópia da base, antes de tocarem na verdadeira.

    uv run python -m scripts.rehearse_migration <cópia.sql>

Restaura a cópia numa base à parte, corre o `alembic upgrade head` e confirma que nada do
que lá estava mudou.
"""

import os
import subprocess
import sys
from pathlib import Path

from sqlalchemy import (
    Connection,
    Text,
    cast,
    column,
    create_engine,
    func,
    inspect,
    make_url,
    select,
    table,
    text,
)
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.pool import NullPool

from app.config import settings

# A única base que este script apaga.
REHEARSAL = "prumo_rehearsal"
BACKEND = Path(__file__).resolve().parents[1]


def table_columns(connection: Connection) -> dict[str, list[str]]:
    inspector = inspect(connection)
    return {
        name: [c["name"] for c in inspector.get_columns(name, schema="public")]
        for name in inspector.get_table_names(schema="public")
        if name != "alembic_version"
    }


def fingerprints(
    connection: Connection, columns: dict[str, list[str]]
) -> dict[str, tuple[int, str] | str]:
    """Por tabela: (linhas, hash do conteúdo), ou o que desapareceu."""
    current = table_columns(connection)
    result: dict[str, tuple[int, str] | str] = {}
    for name, wanted in columns.items():
        if name not in current:
            result[name] = "tabela apagada"
            continue
        missing = [c for c in wanted if c not in current[name]]
        if missing:
            result[name] = f"colunas apagadas: {', '.join(missing)}"
            continue
        source = table(name, *(column(c) for c in wanted), schema="public")
        row = func.md5(cast(func.row(*source.c), Text)).label("h")
        rows = select(row).select_from(source).subquery()
        # Ordenar os hashes das linhas torna o total independente da ordem delas.
        joined = func.string_agg(rows.c.h, aggregate_order_by(text("''"), rows.c.h))
        query = select(func.count(), func.md5(func.coalesce(joined, "")))
        count, digest = connection.execute(query.select_from(rows)).one()
        result[name] = (count, digest)
    return result


def compare(before: dict, after: dict) -> tuple[bool, list[str]]:
    """Devolve se está tudo igual e uma linha por tabela."""
    equal, lines = True, []
    for name, old in before.items():
        new = after[name]
        if new == old:
            lines.append(f"{name}: {old[0]} linhas, igual")
            continue
        equal = False
        if isinstance(new, str):
            reason = new
        elif new[0] != old[0]:
            reason = f"{old[0]} linhas antes, {new[0]} depois"
        else:
            reason = f"{old[0]} linhas, conteúdo mudou"
        lines.append(f"{name}: DIFERENTE ({reason})")
    return equal, lines


def restore(backup: Path) -> None:
    # O psql do contentor: o do Mac é mais antigo do que o servidor.
    psql = 'psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$1"'
    with backup.open("rb") as dump:
        done = subprocess.run(
            [
                "docker",
                "compose",
                "exec",
                "-T",
                "db",
                "sh",
                "-c",
                psql,
                "sh",
                REHEARSAL,
            ],
            stdin=dump,
            stdout=subprocess.DEVNULL,
            cwd=BACKEND,
            check=False,
        )
    if done.returncode:
        sys.exit("Não consegui restaurar a cópia.")


def migrate(database_url: str, password: str | None) -> None:
    done = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env=os.environ | {"DATABASE_URL": database_url},
        cwd=BACKEND,
        capture_output=True,
        text=True,
        check=False,
    )
    # Um erro do alembic pode trazer o URL inteiro: esconde-se antes de mostrar.
    output = (done.stdout + done.stderr).replace(database_url, "***")
    if password:
        output = output.replace(password, "***")
    print(output, end="", flush=True)
    if done.returncode:
        sys.exit("A migração falhou no ensaio.")


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("Uso: uv run python -m scripts.rehearse_migration <cópia.sql>")
    backup = Path(sys.argv[1]).resolve()
    if not backup.is_file() or backup.stat().st_size == 0:
        sys.exit(f"A cópia {backup.name} não existe ou está vazia.")
    # Com um \connect, o psql saía da base de ensaio e escrevia noutra.
    with backup.open("rb") as dump:
        if any(line.startswith((b"\\connect", b"\\c ")) for line in dump):
            sys.exit(f"A cópia {backup.name} muda de base (\\connect): não a restauro.")
    url = make_url(settings.database_url)
    if url.database == REHEARSAL:
        sys.exit(f"O DATABASE_URL aponta para {REHEARSAL}, que este script apaga.")

    drop = text(f"DROP DATABASE IF EXISTS {REHEARSAL} WITH (FORCE)")
    admin = create_engine(
        url.set(database="postgres"), isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
    copy = url.set(database=REHEARSAL)
    engine = create_engine(copy, poolclass=NullPool)
    with admin.connect() as server:
        server.execute(drop)
        server.execute(text(f"CREATE DATABASE {REHEARSAL}"))
    try:
        restore(backup)
        with engine.connect() as connection:
            # Um "?dbname=" no URL passava à frente do nome: nunca migrar outra base.
            if connection.scalar(select(func.current_database())) != REHEARSAL:
                sys.exit(f"A ligação não foi dar a {REHEARSAL}: não migro.")
            columns = table_columns(connection)
            before = fingerprints(connection, columns)
        migrate(copy.render_as_string(hide_password=False), url.password)
        with engine.connect() as connection:
            equal, lines = compare(before, fingerprints(connection, columns))
        print("\n".join(lines), flush=True)
        if not equal:
            sys.exit("O ensaio encontrou diferenças: a base verdadeira não foi tocada.")
    finally:
        with admin.connect() as server:
            server.execute(drop)


if __name__ == "__main__":
    main()
