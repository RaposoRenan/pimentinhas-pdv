"""
Serviço de autenticação e sessões.

O que este arquivo faz:
  1. Gera e verifica hashes seguros de senha (usando bcrypt)
  2. Cria tokens de sessão aleatórios (o que fica no cookie do navegador)
  3. Guarda as sessões ativas em memória com prazo de expiração
  4. Define para qual página cada tipo de usuário é redirecionado

Por que sessões em memória e não no banco de dados?
  Para um PDV local com poucas conexões simultâneas, sessões em memória
  são simples e rápidas. Se o servidor reiniciar, os usuários precisam
  logar de novo — comportamento aceitável para este caso de uso.
"""

import secrets
from datetime import datetime, timedelta
from typing import Optional

import bcrypt  # pip install bcrypt — hash seguro para senhas


# ─── Constantes ───────────────────────────────────────────────────────────────

# Quanto tempo uma sessão de login fica ativa (em horas)
SESSION_DURATION_HOURS = 8

# Para qual página cada perfil é redirecionado após o login.
# Se adicionar um novo perfil, adicione aqui também.
PERFIL_PAGINAS: dict[str, str] = {
    "admin":     "/admin",
    "atendente": "/atendente",
    "cozinha":   "/cozinha",
    "caixa":     "/caixa",
}

# Armazenamento das sessões ativas em memória.
# Chave: token (string aleatória que fica no cookie)
# Valor: dicionário com dados do usuário e data de expiração
_sessions: dict[str, dict] = {}


# ─── Funções de senha ─────────────────────────────────────────────────────────

def hash_senha(senha: str) -> str:
    """
    Transforma a senha em texto puro num hash seguro para guardar no banco.

    O bcrypt adiciona um "salt" aleatório automaticamente, então duas
    chamadas com a mesma senha geram hashes diferentes — isso é intencional
    e protege contra ataques de dicionário.

    Exemplo:
        hash_senha("admin123") → "$2b$12$abc...xyz" (string longa)
    """
    senha_em_bytes = senha.encode("utf-8")          # bcrypt precisa de bytes, não string
    hash_gerado = bcrypt.hashpw(senha_em_bytes, bcrypt.gensalt())
    return hash_gerado.decode("utf-8")              # converte de volta para string para guardar no banco


def verificar_senha(senha: str, senha_hash: str) -> bool:
    """
    Verifica se a senha digitada pelo usuário corresponde ao hash guardado no banco.

    Retorna True se a senha estiver correta, False caso contrário.
    Nunca compara as strings diretamente — usa bcrypt para comparação segura.
    """
    return bcrypt.checkpw(
        senha.encode("utf-8"),
        senha_hash.encode("utf-8"),
    )


# ─── Funções de sessão ────────────────────────────────────────────────────────

def criar_sessao(user_id: int, perfil: str, nome: str) -> str:
    """
    Cria uma nova sessão para o usuário e retorna o token.

    O token é uma string aleatória de 32 bytes (256 bits) — praticamente
    impossível de adivinhar. Ele é guardado num cookie no navegador do usuário
    e enviado em cada requisição para identificar quem está logado.

    Parâmetros:
        user_id: ID do usuário no banco de dados
        perfil:  "admin", "atendente", "cozinha" ou "caixa"
        nome:    Nome completo do usuário (para exibir na tela)

    Retorna:
        O token (string) que deve ser colocado no cookie "session"
    """
    token = secrets.token_urlsafe(32)  # gera 32 bytes aleatórios em base64 seguro para URLs
    _sessions[token] = {
        "user_id":    user_id,
        "perfil":     perfil,
        "nome":       nome,
        "expires_at": datetime.now() + timedelta(hours=SESSION_DURATION_HOURS),
    }
    return token


def get_user_id_sessao(token: str) -> Optional[int]:
    """
    Dado um token de sessão, retorna o ID do usuário.

    Retorna None se:
      - O token não existir (usuário não logado)
      - O token estiver expirado (sessão vencida após 8 horas)
    """
    sessao = _sessions.get(token)
    if not sessao:
        return None

    # Verifica se a sessão ainda está dentro do prazo
    if datetime.now() > sessao["expires_at"]:
        del _sessions[token]    # limpa sessão expirada da memória
        return None

    return sessao["user_id"]


def get_sessao_info(token: str) -> Optional[dict]:
    """
    Retorna os dados da sessão para exibir nas templates HTML.
    Usado pelo context_processor em main.py para injetar o usuário em todas as páginas.

    Retorna um dicionário com:
        {"user_id": 1, "nome": "Renan", "perfil": "admin"}
    Ou None se a sessão for inválida.
    """
    sessao = _sessions.get(token)
    if not sessao:
        return None

    if datetime.now() > sessao["expires_at"]:
        del _sessions[token]
        return None

    return {
        "user_id": sessao["user_id"],
        "nome":    sessao["nome"],
        "perfil":  sessao["perfil"],
    }


def encerrar_sessao(token: str) -> None:
    """
    Remove a sessão da memória (logout do usuário).
    O .pop(token, None) não levanta erro se o token não existir.
    """
    _sessions.pop(token, None)
