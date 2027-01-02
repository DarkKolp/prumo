"""Um login que só existe na máquina de quem desenvolve, para testar com dados inventados.

    uv run uvicorn scripts.dev_login:app --reload --port 8001

Serve a app verdadeira e um substituto do Supabase Auth: qualquer endereço `@example.com`
entra com a palavra-passe `prumo-dev`. Só arranca na base `prumo_dev`.
NUNCA pode servir a app real: quem lhe chegar entra como quiser.
"""

import time
import uuid

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from jwt.algorithms import ECAlgorithm
from sqlalchemy import make_url
from starlette.routing import Mount

from app.config import settings
from app.main import app

if make_url(settings.database_url).database != "prumo_dev":
    raise SystemExit("O login de desenvolvimento só arranca com a base prumo_dev.")

settings.supabase_url = "http://localhost:8001"
settings.supabase_publishable_key = "chave-inventada"
# Sem chave, o chat responde 503 em vez de gastar dinheiro no modelo.
settings.openrouter_api_key = None

# Chave fixa, para um --reload não acabar com a sessão. Só este processo local confia nela.
KEY = ec.derive_private_key(12345, ec.SECP256R1())
KID = "dev"

auth = FastAPI()
auth.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# async: a app pede isto a si própria enquanto verifica um token, e não pode ficar à espera
# de uma thread livre.
@auth.get("/.well-known/jwks.json")
async def jwks():
    key = ECAlgorithm.to_jwk(KEY.public_key(), as_dict=True)
    return {"keys": [{**key, "kid": KID, "alg": "ES256", "use": "sig"}]}


@auth.post("/token")
def token(body: dict, grant_type: str = ""):
    email = None
    if grant_type == "password" and body.get("password") == "prumo-dev":
        email = body.get("email")
    elif grant_type == "refresh_token":
        email = body.get("refresh_token")  # O refresh token é o próprio endereço.
    email = str(email or "").lower()
    if not email.endswith("@example.com"):
        error = {
            "error_code": "invalid_credentials",
            "msg": "Invalid login credentials",
        }
        return JSONResponse(status_code=400, content=error)

    user = {
        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, email)),
        "email": email,
        "aud": "authenticated",
    }
    expires_at = int(time.time()) + 3600
    claims = {
        "sub": user["id"],
        "email": email,
        "aud": user["aud"],
        "iss": f"{settings.supabase_url}/auth/v1",
        "exp": expires_at,
    }
    return {
        "access_token": jwt.encode(claims, KEY, "ES256", headers={"kid": KID}),
        "token_type": "bearer",
        "expires_in": 3600,
        "expires_at": expires_at,
        "refresh_token": email,
        "user": user,
    }


# À frente de tudo: o mount em "/" da app taparia este.
app.router.routes.insert(0, Mount("/auth/v1", auth))
