import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from database import get_db
from models import Usuario
from routers.auth import router as auth_router
from routers.cardapio import router as cardapio_router
from routers.caixa import router as caixa_router
from routers.mesas import router as mesas_router
from routers.pedidos import router as pedidos_router
from routers.admin_router import router as admin_router
from routers.relatorios import router as relatorios_router
from routers.usuarios import router as usuarios_router
from seed_data import seed
from services.auth import get_sessao_info, get_user_id_sessao, PERFIL_PAGINAS
from services.websocket_manager import manager

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

_PUBLIC_PATHS = {"/login", "/logout"}
_PUBLIC_PREFIXES = ("/static",)


@asynccontextmanager
async def lifespan(app: FastAPI):
    seed()
    logger.info("Sistema Pimentinhas Lanches iniciado!")
    yield


app = FastAPI(title="Pimentinhas Lanches", lifespan=lifespan)

app.mount("/static", StaticFiles(directory="static"), name="static")


# ── Auth middleware ────────────────────────────────────────────────────────────

@app.middleware("http")
async def auth_middleware(request: Request, call_next):
    if request.url.path in _PUBLIC_PATHS or request.url.path.startswith(_PUBLIC_PREFIXES):
        return await call_next(request)

    token = request.cookies.get("session")
    user_id = get_user_id_sessao(token) if token else None

    if user_id is None:
        if request.url.path.startswith("/api/"):
            return JSONResponse({"detail": "Não autenticado"}, status_code=401)
        return RedirectResponse("/login", status_code=302)

    return await call_next(request)


# ── Templates com context processor ───────────────────────────────────────────

def _ctx_usuario(request: Request) -> dict:
    token = request.cookies.get("session")
    return {"usuario": get_sessao_info(token) if token else None}


templates = Jinja2Templates(directory="templates", context_processors=[_ctx_usuario])

# ── Routers ───────────────────────────────────────────────────────────────────

app.include_router(auth_router)
app.include_router(cardapio_router)
app.include_router(mesas_router)
app.include_router(pedidos_router)
app.include_router(caixa_router)
app.include_router(admin_router)
app.include_router(relatorios_router)
app.include_router(usuarios_router)


# ── Helper ────────────────────────────────────────────────────────────────────

def _get_user(request: Request, db: Session) -> Usuario | None:
    token = request.cookies.get("session")
    user_id = get_user_id_sessao(token) if token else None
    if not user_id:
        return None
    return db.query(Usuario).filter(Usuario.id == user_id, Usuario.ativo == True).first()


# ── Páginas ───────────────────────────────────────────────────────────────────

@app.get("/")
def index(request: Request, db: Session = Depends(get_db)):
    user = _get_user(request, db)
    destino = PERFIL_PAGINAS.get(user.perfil, "/login") if user else "/login"
    return RedirectResponse(destino, status_code=302)


@app.get("/admin")
def admin_page(request: Request, db: Session = Depends(get_db)):
    user = _get_user(request, db)
    if not user or user.perfil != "admin":
        return RedirectResponse(PERFIL_PAGINAS.get(user.perfil, "/login") if user else "/login", status_code=302)
    return templates.TemplateResponse(request, "admin.html")


@app.get("/atendente")
def atendente(request: Request, db: Session = Depends(get_db)):
    user = _get_user(request, db)
    if not user or user.perfil not in ("admin", "atendente"):
        return RedirectResponse(PERFIL_PAGINAS.get(user.perfil, "/login") if user else "/login", status_code=302)
    return templates.TemplateResponse(request, "atendente.html")


@app.get("/cozinha")
def cozinha(request: Request, db: Session = Depends(get_db)):
    user = _get_user(request, db)
    if not user or user.perfil not in ("admin", "cozinha"):
        return RedirectResponse(PERFIL_PAGINAS.get(user.perfil, "/login") if user else "/login", status_code=302)
    return templates.TemplateResponse(request, "cozinha.html")


@app.get("/caixa")
def caixa_page(request: Request, db: Session = Depends(get_db)):
    user = _get_user(request, db)
    if not user or user.perfil not in ("admin", "caixa"):
        return RedirectResponse(PERFIL_PAGINAS.get(user.perfil, "/login") if user else "/login", status_code=302)
    return templates.TemplateResponse(request, "caixa.html")


@app.get("/relatorios")
def relatorios_page(request: Request, db: Session = Depends(get_db)):
    user = _get_user(request, db)
    if not user or user.perfil != "admin":
        return RedirectResponse(PERFIL_PAGINAS.get(user.perfil, "/login") if user else "/login", status_code=302)
    return templates.TemplateResponse(request, "relatorios.html")


# ── WebSocket ─────────────────────────────────────────────────────────────────

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, room: str = "admin"):
    await manager.connect(websocket, room)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, room)
