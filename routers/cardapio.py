"""
Rotas do cardápio.

GET   /api/cardapio          → lista todos os itens agrupados por categoria
PATCH /api/cardapio/{id}     → ativa ou desativa um item (admin)
"""

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Categoria, ItemCardapio
from schemas import ItemCardapioUpdate
from services.websocket_manager import manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/cardapio", tags=["cardapio"])


@router.get("")
def listar_cardapio(db: Session = Depends(get_db)):
    """
    Retorna o cardápio completo, agrupado por categoria.

    Resultado ordenado pela coluna 'ordem' da categoria,
    e os itens dentro de cada categoria por nome (definido no relationship).

    Exemplo de retorno:
        [
            {
                "id": 1,
                "nome": "Lanches de Hambúrguer",
                "itens": [
                    {"id": 1, "nome": "Americano", "preco": 23.0, "disponivel": true},
                    ...
                ]
            },
            ...
        ]
    """
    categorias = db.query(Categoria).order_by(Categoria.ordem).all()

    return [
        {
            "id":    cat.id,
            "nome":  cat.nome,
            "itens": [
                {
                    "id":         item.id,
                    "nome":       item.nome,
                    "preco":      item.preco,
                    "disponivel": item.disponivel,
                }
                for item in cat.itens       # cat.itens já vem ordenado por nome (ver models.py)
            ],
        }
        for cat in categorias
    ]


@router.patch("/{item_id}")
async def atualizar_disponibilidade(
    item_id: int,
    dados:   ItemCardapioUpdate,
    db:      Session = Depends(get_db),
):
    """
    Ativa ou desativa um item do cardápio.

    Após salvar no banco, notifica todas as telas via WebSocket para que
    a interface atualize em tempo real sem precisar de F5.

    Parâmetros:
        item_id: ID do item (número inteiro na URL)
        dados:   {"disponivel": true} ou {"disponivel": false}
    """
    item = db.query(ItemCardapio).filter(ItemCardapio.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail=f"Item #{item_id} não encontrado.")

    item.disponivel = dados.disponivel
    db.commit()
    logger.info(f"Cardápio: item #{item_id} '{item.nome}' disponível={dados.disponivel}")

    # Notifica TODAS as salas (atendente e caixa também precisam saber)
    await manager.broadcast_todos({
        "evento":    "cardapio_atualizado",
        "item_id":   item_id,
        "disponivel": dados.disponivel,
    })

    return {"ok": True, "item_id": item_id, "disponivel": dados.disponivel}
