"""
Rotas de gerenciamento de usuários (somente admin).

GET    /api/usuarios       → lista todos os usuários
POST   /api/usuarios       → cria um novo usuário
PATCH  /api/usuarios/{id}  → atualiza nome, perfil, status ou senha
DELETE /api/usuarios/{id}  → desativa o usuário (soft delete — não apaga do banco)

Nota sobre "soft delete":
  Ao "deletar" um usuário, apenas setamos ativo=False.
  O registro permanece no banco para manter histórico.
  O usuário desativado não consegue mais fazer login.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Usuario
from schemas import UsuarioCreate, UsuarioUpdate
from services.auth import hash_senha

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/usuarios", tags=["usuarios"])


@router.get("")
def listar_usuarios(db: Session = Depends(get_db)):
    """
    Lista todos os usuários (ativos e inativos).
    A senha nunca é retornada — apenas o hash não, que nem isso.
    """
    usuarios = db.query(Usuario).order_by(Usuario.nome).all()
    return [
        {
            "id":         u.id,
            "nome":       u.nome,
            "username":   u.username,
            "perfil":     u.perfil,
            "ativo":      u.ativo,
            "criado_em":  u.criado_em.isoformat() if u.criado_em else None,
        }
        for u in usuarios
    ]


@router.post("", status_code=201)
def criar_usuario(dados: UsuarioCreate, db: Session = Depends(get_db)):
    """
    Cria um novo usuário no sistema.

    Perfis válidos: "admin", "atendente", "cozinha", "caixa"

    Corpo da requisição:
        {
            "nome":     "João Silva",
            "username": "joao",
            "senha":    "senha123",
            "perfil":   "atendente"
        }
    """
    perfis_validos = {"admin", "atendente", "cozinha", "caixa"}
    if dados.perfil not in perfis_validos:
        raise HTTPException(
            status_code=400,
            detail=f"Perfil '{dados.perfil}' inválido. Válidos: {perfis_validos}",
        )

    # Verifica se o username já existe (deve ser único)
    existente = db.query(Usuario).filter(Usuario.username == dados.username).first()
    if existente:
        raise HTTPException(
            status_code=409,    # 409 Conflict = recurso já existe
            detail=f"Username '{dados.username}' já está em uso.",
        )

    novo_usuario = Usuario(
        nome=dados.nome,
        username=dados.username,
        senha_hash=hash_senha(dados.senha),     # NUNCA salva a senha em texto puro
        perfil=dados.perfil,
        ativo=True,
    )
    db.add(novo_usuario)
    db.commit()
    db.refresh(novo_usuario)    # atualiza o objeto com o ID gerado pelo banco

    logger.info(f"Novo usuário criado: '{dados.username}' | perfil='{dados.perfil}'")

    return {
        "ok":       True,
        "id":       novo_usuario.id,
        "username": novo_usuario.username,
        "perfil":   novo_usuario.perfil,
    }


@router.patch("/{usuario_id}")
def atualizar_usuario(
    usuario_id: int,
    dados:      UsuarioUpdate,
    db:         Session = Depends(get_db),
):
    """
    Atualiza dados de um usuário existente.
    Somente os campos enviados no corpo são alterados (PATCH parcial).

    Campos opcionais:
        nome:   novo nome completo
        perfil: novo perfil ("admin", "atendente", etc.)
        ativo:  true para reativar, false para desativar
        senha:  nova senha (será transformada em hash automaticamente)
    """
    usuario = db.query(Usuario).filter(Usuario.id == usuario_id).first()
    if not usuario:
        raise HTTPException(status_code=404, detail=f"Usuário #{usuario_id} não encontrado.")

    # Atualiza apenas os campos que foram enviados (não None)
    if dados.nome is not None:
        usuario.nome = dados.nome

    if dados.perfil is not None:
        perfis_validos = {"admin", "atendente", "cozinha", "caixa"}
        if dados.perfil not in perfis_validos:
            raise HTTPException(
                status_code=400,
                detail=f"Perfil '{dados.perfil}' inválido.",
            )
        usuario.perfil = dados.perfil

    if dados.ativo is not None:
        usuario.ativo = dados.ativo

    if dados.senha is not None:
        usuario.senha_hash = hash_senha(dados.senha)    # faz o hash da nova senha

    db.commit()
    logger.info(f"Usuário #{usuario_id} '{usuario.username}' atualizado.")

    return {
        "ok":       True,
        "id":       usuario.id,
        "username": usuario.username,
        "perfil":   usuario.perfil,
        "ativo":    usuario.ativo,
    }


@router.delete("/{usuario_id}")
def desativar_usuario(usuario_id: int, db: Session = Depends(get_db)):
    """
    Desativa um usuário (soft delete).

    O usuário não consegue mais logar, mas os registros de pedidos
    e pagamentos associados a ele são preservados no banco.
    """
    usuario = db.query(Usuario).filter(Usuario.id == usuario_id).first()
    if not usuario:
        raise HTTPException(status_code=404, detail=f"Usuário #{usuario_id} não encontrado.")

    if not usuario.ativo:
        raise HTTPException(status_code=400, detail="Usuário já está desativado.")

    usuario.ativo = False
    db.commit()
    logger.info(f"Usuário #{usuario_id} '{usuario.username}' desativado.")

    return {
        "ok":       True,
        "mensagem": f"Usuário '{usuario.username}' desativado com sucesso.",
    }
