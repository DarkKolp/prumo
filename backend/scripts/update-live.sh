#!/usr/bin/env bash
# Atualiza a app real (a pasta prumo-live, ao lado do repo) para a main e reinicia-a em Docker.
# Para no primeiro erro: nada é migrado sem uma cópia da base e um ensaio feito sobre ela.
set -euo pipefail

cd "$(dirname "$0")/../../../prumo-live/backend"

env_value() { sed -n "s/^$1=//p" .env; }

# O nome da base vem do DATABASE_URL: a cópia é sempre da base que vai ser migrada.
db=$(env_value DATABASE_URL)
db=${db##*/}
backup_dir=$(env_value BACKUP_DIR)
backup="${backup_dir:?falta no .env da prumo-live}/prumo-$(date +%F-%H%M%S).sql"

echo "1/7 Cópia da base ${db:?falta o DATABASE_URL no .env} para $backup"
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$1"' sh "$db" > "$backup"
[ -s "$backup" ] || { echo "A cópia ficou vazia." >&2; exit 1; }

echo "2/7 Código da main"
git pull --ff-only

echo "3/7 Dependências"
uv sync --locked

echo "4/7 Ensaio das migrações numa cópia"
uv run python -m scripts.rehearse_migration "$backup"

echo "5/7 Imagens"
# O ngrok vem já: uma descarga falhada para aqui, com a app antiga de pé.
docker compose -f compose.live.yaml pull ngrok
docker compose -f compose.live.yaml build

echo "6/7 Migrações"
uv run alembic upgrade head

echo "7/7 Arrancar na porta 8000"
# A app antiga corria fora do Docker. Procura-se pelo comando e não pela porta: depois, quem
# escuta na 8000 é o próprio Docker Desktop.
old_app() { pgrep -f 'uvicorn app\.main:app --port 8000$'; }
if pids=$(old_app); then kill $pids 2> /dev/null || true; fi
for _ in {1..30}; do old_app > /dev/null || break; sleep 1; done
if old_app > /dev/null; then echo "A app antiga não parou." >&2; exit 1; fi
docker compose -f compose.live.yaml up -d
# --retry-all-errors: o Docker aceita a ligação antes de a app estar pronta, e depois corta-a.
curl -fs -o /dev/null --retry 30 --retry-delay 1 --retry-all-errors http://127.0.0.1:8000/health \
  || { echo "A app não arrancou. Ver: docker compose -f compose.live.yaml logs api" >&2; exit 1; }
# O /health só prova a API: aqui vê-se se o túnel ou a cópia estão sempre a reiniciar.
docker compose -f compose.live.yaml ps
echo "Feito: http://localhost:8000"
