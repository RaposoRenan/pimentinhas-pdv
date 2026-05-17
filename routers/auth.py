"""
Rotas de autenticação: login e logout.

GET  /login  → exibe o formulário de login
POST /login  → processa o formulário, cria sessão e redireciona
GET  /logout → encerra a sessão e volta para o login
"""

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from database import get_db
from models import Usuario
from services.auth import verificar_senha, criar_sessao, encerrar_sessao, PERFIL_PAGINAS

router = APIRouter(tags=["auth"])


# ── Formulário de login simples (HTML inline) ────────────────────────────────
# O HTML inline evita a dependência de um arquivo de template para esta rota.
# Quando você criar o arquivo templates/login.html, substitua este retorno por:
#     return templates.TemplateResponse(request, "login.html", {"erro": None})

_LOGIN_HTML = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Login — Pimentinhas Lanches</title>
  <style>
    body {{ font-family: sans-serif; display: flex; justify-content: center;
            align-items: center; min-height: 100vh; margin: 0; background: #f5f5f5; }}
    .card {{ background: white; padding: 2rem; border-radius: 8px;
             box-shadow: 0 2px 8px rgba(0,0,0,.15); width: 320px; }}
    h1 {{ margin: 0 0 1.5rem; font-size: 1.4rem; color: #c0392b; text-align: center; }}
    input {{ width: 100%; padding: .6rem; margin: .4rem 0 1rem;
             border: 1px solid #ccc; border-radius: 4px; box-sizing: border-box; }}
    button {{ width: 100%; padding: .75rem; background: #c0392b; color: white;
              border: none; border-radius: 4px; cursor: pointer; font-size: 1rem; }}
    button:hover {{ background: #a93226; }}
    .erro {{ color: #c0392b; background: #fdecea; padding: .5rem; border-radius: 4px;
             margin-bottom: 1rem; text-align: center; font-size: .9rem; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>Pimentinhas Lanches</h1>
    {erro_html}
    <form method="post" action="/login">
      <label>Usuário</label>
      <input type="text" name="username" required autofocus>
      <label>Senha</label>
      <input type="password" name="senha" required>
      <button type="submit">Entrar</button>
    </form>
  </div>
</body>
</html>"""


@router.get("/login", response_class=HTMLResponse)
def pagina_login():
    """Exibe o formulário de login (sem mensagem de erro)."""
    return HTMLResponse(_LOGIN_HTML.format(erro_html=""))


@router.post("/login")
def fazer_login(
    request: Request,
    username: str = Form(...),      # Form(...) lê o campo "username" do formulário HTML
    senha:    str = Form(...),      # Form(...) lê o campo "senha"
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
    # Busca o usuário ativo com o username informado
    usuario = db.query(Usuario).filter(
        Usuario.username == username,
        Usuario.ativo    == True,       # impede login de contas desativadas
    ).first()

    # Verifica credenciais
    if not usuario or not verificar_senha(senha, usuario.senha_hash):
        erro_html = '<div class="erro">Usuário ou senha incorretos.</div>'
        return HTMLResponse(
            _LOGIN_HTML.format(erro_html=erro_html),
            status_code=401,
        )

    # Cria o token de sessão
    token = criar_sessao(usuario.id, usuario.perfil, usuario.nome)

    # Para onde redirecionar baseado no perfil
    destino = PERFIL_PAGINAS.get(usuario.perfil, "/login")

    # Cria a resposta de redirecionamento e define o cookie de sessão
    resposta = RedirectResponse(destino, status_code=302)
    resposta.set_cookie(
        key="session",
        value=token,
        httponly=True,      # JavaScript não consegue ler este cookie (proteção XSS)
        samesite="lax",     # proteção CSRF básica
    )
    return resposta


@router.get("/logout")
def fazer_logout(request: Request):
    """
    Encerra a sessão do usuário e redireciona para o login.
    Remove o token da memória e apaga o cookie do navegador.
    """
    token = request.cookies.get("session")
    if token:
        encerrar_sessao(token)      # remove da memória

    resposta = RedirectResponse("/login", status_code=302)
    resposta.delete_cookie("session")   # apaga o cookie do navegador
    return resposta
