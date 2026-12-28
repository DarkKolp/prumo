#!/usr/bin/env bash
# Atualiza a app real (a pasta prumo-live, ao lado do repo) para a main e reinicia-a na porta 8000.
# Para no primeiro erro: nada é migrado sem uma cópia da base.
set -euo pipefail

cd "$(dirname "$0")/../../../prumo-live/backend"

env_value() { sed -n "s/^$1=//p" .env; }

# O nome da base vem do DATABASE_URL: a cópia é sempre da base que vai ser migrada.
db=$(env_value DATABASE_URL)
db=${db##*/}
backup_dir=$(env_value BACKUP_DIR)
backup="${backup_dir:?falta no .env da prumo-live}/prumo-$(date +%F-%H%M%S).sql"

echo "1/5 Cópia da base ${db:?falta o DATABASE_URL no .env} para $backup"
docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" "$1"' sh "$db" > "$backup"
[ -s "$backup" ] || { echo "A cópia ficou vazia." >&2; exit 1; }

echo "2/5 Código da main"
git pull --ff-only

echo "3/5 Dependências"
uv sync --locked

echo "4/5 Migrações"
uv run alembic upgrade head

echo "5/5 Reiniciar na porta 8000"
listening() { lsof -t -i tcp:8000 -sTCP:LISTEN; }
if pids=$(listening); then kill $pids; fi
while listening > /dev/null; do sleep 1; done
log="$HOME/Library/Logs/prumo-live.log"
nohup uv run uvicorn app.main:app --port 8000 < /dev/null > "$log" 2>&1 &
curl -fsS -o /dev/null --retry 30 --retry-delay 1 --retry-connrefused http://127.0.0.1:8000/health \
  || { echo "A app não arrancou. Ver $log" >&2; exit 1; }
echo "Feito: http://localhost:8000"
