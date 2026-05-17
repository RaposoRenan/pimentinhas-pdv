"""
Rotas de autenticação: login e logout.

GET  /login  → exibe o formulário de login
POST /login  → processa o formulário, cria sessão e redireciona
GET  /logout → encerra a sessão e volta para o login
"""

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from database import get_db
from models import Usuario
from services.auth import verificar_senha, criar_sessao, encerrar_sessao, PERFIL_PAGINAS

router = APIRouter(tags=["auth"])

# Instância de templates própria para o login (não usa context_processors,
# pois o usuário ainda não está autenticado nessas rotas).
_templates = Jinja2Templates(directory="templates")


@router.get("/login")
def pagina_login(request: Request):
    """Exibe o formulário de login (sem mensagem de erro)."""
    return _templates.TemplateResponse(request, "login.html", {"erro": None})


@router.post("/login")
def fazer_login(
    request: Request,
    username: str = Form(...),
    senha:    str = Form(...),
    db:       Session = Depends(get_db),
):
    """
    Processa o formulário de login.

    Fluxo:
      1. Busca o usuário no banco pelo username
      2. Verifica se a senha está correta (bcrypt)
      3. Se tudo certo: cria sessão, coloca o token no cookie e redireciona
      4. Se errado: volta para o login com mensagem de erro
    """
    usuario = db.query(Usuario).filter(
        Usuario.username == username,
        Usuario.ativo    == True,
    ).first()

    if not usuario or not verificar_senha(senha, usuario.senha_hash):
        return _templates.TemplateResponse(
            request,
            "login.html",
            {"erro": "Usuário ou senha incorretos."},
            status_code=401,
        )

    token = criar_sessao(usuario.id, usuario.perfil, usuario.nome)
    destino = PERFIL_PAGINAS.get(usuario.perfil, "/login")

    resposta = RedirectResponse(destino, status_code=302)
    resposta.set_cookie(
        key="session",
        value=token,
        httponly=True,
        samesite="lax",
    )
    return resposta


@router.get("/logout")
def fazer_logout(request: Request):
    """Encerra a sessão e redireciona para o login."""
    token = request.cookies.get("session")
    if token:
        encerrar_sessao(token)

    resposta = RedirectResponse("/login", status_code=302)
    resposta.delete_cookie("session")
    return resposta
