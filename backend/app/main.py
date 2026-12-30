from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import services
from app.agent.checkpoint import checkpointer, pool
from app.agent.router import router as agent_router
from app.config import settings
from app.routers import home, routines, spaces, tasks
from app.schemas import ConfigOut, HealthOut


@asynccontextmanager
async def lifespan(app: FastAPI):
    """O que está antes do `yield` corre no arranque; o que está depois, ao fechar."""
    pool.open()
    try:
        # Cria as tabelas dos checkpoints se faltarem. Se já existirem, não faz nada.
        checkpointer.setup()
        yield
    finally:
        pool.close()


app = FastAPI(lifespan=lifespan)
app.include_router(agent_router)
app.include_router(spaces.router)
app.include_router(tasks.router)
app.include_router(routines.router)
app.include_router(home.router)


@app.exception_handler(services.NotMemberError)
def not_member(request: Request, error: services.NotMemberError):
    # 404 e não 403: quem não é membro nem fica a saber se aquilo existe.
    return JSONResponse(status_code=404, content={"detail": "Not found"})


@app.exception_handler(ValueError)
def invalid_value(request: Request, error: ValueError):
    # Os serviços recusam pedidos inválidos com ValueError (inclui UnknownTagError):
    # para quem chama a API isso é um 422, com a explicação do serviço.
    return JSONResponse(status_code=422, content={"detail": str(error)})


@app.get("/config", response_model=ConfigOut)
def public_config():
    """O que a página precisa para fazer login. Nada aqui é secreto."""
    return {
        "supabase_url": settings.supabase_url,
        "supabase_publishable_key": settings.supabase_publishable_key,
    }


@app.get("/health", response_model=HealthOut)
def check_status():
    return {"status": "ok"}


# Tem de ser a ÚLTIMA linha: o mount em "/" apanha todos os caminhos que ainda
# não tenham dono, por isso, se viesse antes, tapava os endpoints de cima.
app.mount(
    "/",
    StaticFiles(directory=Path(__file__).parent / "static", html=True),
    name="static",
)
