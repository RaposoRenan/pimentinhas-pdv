"""
Rotas de mesas.

GET /api/mesas           → lista todas as mesas com status e pedidos abertos
GET /api/mesas/{numero}  → detalhes de uma mesa específica
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Mesa

router = APIRouter(prefix="/api/mesas", tags=["mesas"])


def _resumo_mesa(mesa: Mesa) -> dict:
    """
    Monta o dicionário de resumo de uma mesa.

    Helper interno (começa com _ por convenção) que evita repetição
    entre os dois endpoints deste arquivo.
    """
    # Filtra apenas pedidos que ainda não foram pagos ou cancelados
    pedidos_abertos = [
        p for p in mesa.pedidos
        if p.status not in ("pago", "cancelado")
    ]

    # Calcula o total em aberto somando (quantidade × preço unitário) de todos os itens
    total_aberto = sum(
        item.quantidade * item.preco_unitario
        for pedido in pedidos_abertos
        for item in pedido.itens
    )

    return {
        "id":             mesa.id,
        "numero":         mesa.numero,
        "status":         mesa.status,       # "livre" ou "ocupada"
        "total_aberto":   round(total_aberto, 2),
        "pedidos_abertos": len(pedidos_abertos),
    }


@router.get("")
def listar_mesas(db: Session = Depends(get_db)):
    """
    Lista todas as mesas do restaurante com status e valor em aberto.

    Retorna lista ordenada pelo número da mesa.
    """
    mesas = db.query(Mesa).order_by(Mesa.numero).all()
    return [_resumo_mesa(m) for m in mesas]


@router.get("/{numero}")
def detalhe_mesa(numero: int, db: Session = Depends(get_db)):
    """
    Retorna os detalhes completos de uma mesa, incluindo todos os pedidos abertos
    e seus respectivos itens.

    Parâmetros:
        numero: número da mesa (ex: 5 para a mesa 5)
    """
    mesa = db.query(Mesa).filter(Mesa.numero == numero).first()
    if not mesa:
        raise HTTPException(status_code=404, detail=f"Mesa {numero} não encontrada.")

    pedidos_abertos = [
        p for p in mesa.pedidos
        if p.status not in ("pago", "cancelado")
    ]

    return {
        "id":      mesa.id,
        "numero":  mesa.numero,
        "status":  mesa.status,
        "pedidos": [
            {
                "id":        pedido.id,
                "status":    pedido.status,
                "criado_em": pedido.criado_em.isoformat() if pedido.criado_em else None,
                "itens": [
                    {
                        "id":            item.id,
                        "nome":          item.item.nome,    # item.item acessa ItemCardapio via relationship
                        "quantidade":    item.quantidade,
                        "preco_unitario": item.preco_unitario,
                        "subtotal":      round(item.quantidade * item.preco_unitario, 2),
                        "observacao":    item.observacao,
                    }
                    for item in pedido.itens
                ],
            }
            for pedido in pedidos_abertos
        ],
    }
