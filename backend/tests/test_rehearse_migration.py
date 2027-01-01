"""A comparação do ensaio das migrações (scripts/rehearse_migration.py).

Cada teste cria tabelas inventadas numa transação que é anulada no fim: a base de testes
fica como estava. O restauro precisa do `docker compose` e não se testa aqui.
"""

import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import text

from scripts.rehearse_migration import compare, fingerprints, table_columns

BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def db(engine):
    with engine.connect() as connection:
        for statement in (
            "create table plants (id int primary key, name text, note text)",
            "insert into plants values (1, 'fern', null), (2, 'moss', 'wet')",
            "create table seeds (id int)",
            'create table "Odd Table" ("order" int, "Some Col" text)',
            """insert into "Odd Table" values (1, 'a')""",
        ):
            connection.execute(text(statement))
        yield connection
        connection.rollback()


def rehearse(db, migration):
    """O que o script faz à volta da migração; devolve também a linha de cada tabela."""
    columns = table_columns(db)
    before = fingerprints(db, columns)
    db.execute(text(migration))
    equal, lines = compare(before, fingerprints(db, columns))
    return equal, dict(line.split(": ", 1) for line in lines)


@pytest.mark.parametrize(
    ("migration", "table", "line"),
    [
        (
            "update plants set note = 'dry' where id = 2",
            "plants",
            "DIFERENTE (2 linhas, conteúdo mudou)",
        ),
        (
            "update plants set note = '' where id = 1",
            "plants",
            "DIFERENTE (2 linhas, conteúdo mudou)",
        ),
        (
            "delete from plants where id = 2",
            "plants",
            "DIFERENTE (2 linhas antes, 1 depois)",
        ),
        (
            "alter table plants drop column note",
            "plants",
            "DIFERENTE (colunas apagadas: note)",
        ),
        ("drop table plants", "plants", "DIFERENTE (tabela apagada)"),
        (
            "insert into seeds values (1)",
            "seeds",
            "DIFERENTE (0 linhas antes, 1 depois)",
        ),
        (
            """update "Odd Table" set "Some Col" = 'b'""",
            "Odd Table",
            "DIFERENTE (1 linhas, conteúdo mudou)",
        ),
        (
            'alter table "Odd Table" drop column "Some Col"',
            "Odd Table",
            "DIFERENTE (colunas apagadas: Some Col)",
        ),
    ],
    ids=[
        "changed value",
        "null to empty string",
        "missing row",
        "dropped column",
        "dropped table",
        "row in an empty table",
        "quoted value",
        "quoted column",
    ],
)
def test_a_change_to_old_data_is_reported_with_the_table(db, migration, table, line):
    equal, lines = rehearse(db, migration)

    assert not equal
    assert lines[table] == line


@pytest.mark.parametrize(
    "migration",
    [
        "alter table plants add column height int default 3",
        "create table pots (id int)",
        "update plants set name = name where id = 1",
    ],
    ids=["new column", "new table", "same rows in another order"],
)
def test_what_a_migration_may_do_counts_as_equal(db, migration):
    equal, lines = rehearse(db, migration)

    assert equal
    assert lines["plants"] == "2 linhas, igual"
    assert lines["seeds"] == "0 linhas, igual"
    assert lines["Odd Table"] == "1 linhas, igual"


def test_the_rewrite_above_really_moves_the_row(db):
    db.execute(text("update plants set name = name where id = 1"))

    assert db.scalars(text("select id from plants")).all() == [2, 1]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (None, "não existe ou está vazia"),
        (b"", "não existe ou está vazia"),
        (b"\\connect outra\n", "muda de base"),
    ],
    ids=["missing", "empty", "connect"],
)
def test_the_script_refuses_a_bad_backup(tmp_path, content, message):
    backup = tmp_path / "copia.sql"
    if content is not None:
        backup.write_bytes(content)

    done = subprocess.run(
        [sys.executable, "-m", "scripts.rehearse_migration", str(backup)],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )

    assert done.returncode != 0
    assert message in done.stderr
    assert "Traceback" not in done.stderr
