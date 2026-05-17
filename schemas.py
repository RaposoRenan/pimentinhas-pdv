from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


class ItemPedidoCreate(BaseModel):
    item_id: int
    quantidade: int
    observacao: str = ""


class PedidoCreate(BaseModel):
    mesa_numero: int
    itens: List[ItemPedidoCreate]


class FecharContaRequest(BaseModel):
    forma_pagamento: str
    valor_recebido: Optional[float] = None


class ItemCardapioUpdate(BaseModel):
    disponivel: bool


class PedidoStatusUpdate(BaseModel):
    status: str


class UsuarioCreate(BaseModel):
    nome: str
    username: str
    senha: str
    perfil: str


class UsuarioUpdate(BaseModel):
    nome: Optional[str] = None
    perfil: Optional[str] = None
    ativo: Optional[bool] = None
    senha: Optional[str] = None
