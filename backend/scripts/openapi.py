"""Grava o esquema da API em `openapi.json`, de onde o frontend tira os tipos."""

import json
from pathlib import Path

from app.main import app

path = Path(__file__).resolve().parents[1] / "openapi.json"
schema = json.dumps(app.openapi(), indent=2, ensure_ascii=False)
path.write_text(schema + "\n", encoding="utf-8")
