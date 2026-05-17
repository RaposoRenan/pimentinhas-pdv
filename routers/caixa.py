"""
Rotas do caixa — fechamento de contas e impressão de cupons.

GET  /api/caixa/mesa/{numero}    → retorna a conta aberta da mesa (itens + total)
POST /api/caixa/fechar/{numero}  → fecha a conta, registra o pagamento e imprime o cupom

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
INTEGRAÇÃO COM A IMPRESSORA (Passo 8 do plano)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Ao fechar a conta, o cupom do cliente é impresso em background,
exatamente como o ticket de cozinha em pedidos.py.
Se a impressora falhar, o pagamento já foi registrado no banco
e o cupom vai para a fila de falhas para reimprimir depois.
"""

import asyncio
import logging
from datetime import datetime
from typing import Set

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Mesa, Pedido, Pagamento
from schemas import FecharContaRequest
from services.printer import get_printer, registrar_falha
from services.websocket_manager import manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/caixa", tags=["caixa"])

# Formas de pagamento aceitas pelo sistema
FORMAS_PAGAMENTO = {"dinheiro", "cartao_credito", "cartao_debito", "pix"}

# Referências às tasks de background (evita GC prematuro no Python 3.12+)
_background_tasks: Set[asyncio.Task] = set()


async def _imprimir_cupom_background(dados_cupom: dict):
    """
    Imprime o cupom do cliente em background.
    Mesma lógica do ticket da cozinha — não bloqueia a resposta da API.
    """
    impressora = get_printer()
    loop = asyncio.get_running_loop()   # correto dentro de async def

    try:
        sucesso = await loop.run_in_executor(
            None,
            impressora.imprimir_cupom,
            dados_cupom,
        )
        if not sucesso:
            registrar_falha("cupom", dados_cupom)
            logger.warning(
                f"Cupom da mesa {dados_cupom.get('mesa_numero')} falhou. "
                f"Registrado na fila de falhas."
            )
    except Exception as e:
        registrar_falha("cupom", dados_cupom)
        logger.error(f"Erro inesperado ao imprimir cupom: {e}")


@router.get("/mesa/{numero}")
def ver_conta(numero: int, db: Session = Depends(get_db)):
    """
    Retorna a conta aberta da mesa: todos os itens consumidos e o total.

    Inclui apenas pedidos com status diferente de "pago" e "cancelado".
    Usado pela tela do caixa para exibir o resumo antes de cobrar.

    Parâmetros:
        numero: número da mesa (ex: 5)
    """
    mesa = db.query(Mesa).filter(Mesa.numero == numero).first()
    if not mesa:
        raise HTTPException(status_code=404, detail=f"Mesa {numero} não encontrada.")

    # Coleta todos os pedidos ativos (não pagos, não cancelados)
    pedidos_ativos = [
        p for p in mesa.pedidos
        if p.status not in ("pago", "cancelado")
    ]

    if not pedidos_ativos:
        return {
            "mesa_numero":  numero,
            "status_mesa":  mesa.status,
            "itens":        [],
            "valor_total":  0.0,
            "mensagem":     "Nenhum pedido aberto para esta mesa.",
        }

    # Achata todos os itens de todos os pedidos numa lista única.
    # A chave de agrupamento é (item_id, preco_unitario) — não só item_id.
    #
    # Por que incluir preco_unitario na chave?
    # Se o admin mudou o preço de um item entre dois pedidos da mesma mesa,
    # os itens teriam preco_unitario diferente. Agrupar só por item_id e
    # multiplicar tudo pelo primeiro preço encontrado daria um total errado.
    # Com a tupla como chave, preços diferentes geram linhas separadas.
    itens_agrupados: dict[tuple, dict] = {}

    for pedido in pedidos_ativos:
        for item in pedido.itens:
            chave = (item.item_id, item.preco_unitario)   # tupla garante agrupamento correto
            if chave in itens_agrupados:
                itens_agrupados[chave]["quantidade"] += item.quantidade
            else:
                itens_agrupados[chave] = {
                    "nome":           item.item.nome,
                    "quantidade":     item.quantidade,
                    "preco_unitario": item.preco_unitario,
                }

    # Calcula subtotal de cada linha e total geral
    itens_lista = []
    total = 0.0
    for dados_item in itens_agrupados.values():
        subtotal = dados_item["quantidade"] * dados_item["preco_unitario"]
        total += subtotal
        itens_lista.append({
            **dados_item,
            "subtotal": round(subtotal, 2),
        })

    return {
        "mesa_numero":   numero,
        "status_mesa":   mesa.status,
        "itens":         itens_lista,
        "valor_total":   round(total, 2),
        "num_pedidos":   len(pedidos_ativos),
    }


@router.post("/fechar/{numero}")
async def fechar_conta(
    numero: int,
    dados:  FecharContaRequest,
    db:     Session = Depends(get_db),
):
    """
    Fecha a conta da mesa: registra o pagamento, marca todos os pedidos como
    "pago", libera a mesa e imprime o cupom do cliente.

    Parâmetros:
        numero: número da mesa
        dados:  {
                    "forma_pagamento": "dinheiro",  // ou "pix", "cartao_credito", etc.
                    "valor_recebido":  100.00        // opcional, só necessário para dinheiro
                }

    O troco é calculado automaticamente quando forma="dinheiro".
    """
    # ── Valida a forma de pagamento ──
    forma = dados.forma_pagamento.lower().strip()
    if forma not in FORMAS_PAGAMENTO:
        raise HTTPException(
            status_code=400,
            detail=f"Forma '{forma}' inválida. Aceitas: {FORMAS_PAGAMENTO}",
        )

    # ── Busca a mesa e os pedidos ativos ──
    mesa = db.query(Mesa).filter(Mesa.numero == numero).first()
    if not mesa:
        raise HTTPException(status_code=404, detail=f"Mesa {numero} não encontrada.")

    pedidos_ativos = [
        p for p in mesa.pedidos
        if p.status not in ("pago", "cancelado")
    ]

    if not pedidos_ativos:
        raise HTTPException(
            status_code=400,
            detail=f"Mesa {numero} não tem pedidos em aberto para fechar.",
        )

    # ── Calcula o total a pagar ──
    total = sum(
        item.quantidade * item.preco_unitario
        for pedido in pedidos_ativos
        for item in pedido.itens
    )
    total = round(total, 2)

    # ── Calcula troco (só para dinheiro) ──
    troco = 0.0
    if forma == "dinheiro":
        valor_recebido = dados.valor_recebido or 0.0
        if valor_recebido < total:
            raise HTTPException(
                status_code=400,
                detail=f"Valor recebido (R${valor_recebido:.2f}) é menor que o total "
                       f"(R${total:.2f}).",
            )
        troco = round(valor_recebido - total, 2)

    # ── Monta lista de itens para o cupom ──
    # (necessário antes de fazer commit, enquanto os objetos ainda estão carregados)
    itens_cupom = []
    for pedido in pedidos_ativos:
        for item in pedido.itens:
            itens_cupom.append({
                "nome":          item.item.nome,
                "quantidade":    item.quantidade,
                "preco_unitario": item.preco_unitario,
            })

    # ── Registra o pagamento no banco ──
    agora = datetime.now()
    pagamento = Pagamento(
        mesa_id=mesa.id,
        valor_total=total,
        forma=forma,
        troco=troco,
        pago_em=agora,
    )
    db.add(pagamento)

    # ── Marca todos os pedidos como pagos ──
    for pedido in pedidos_ativos:
        pedido.status = "pago"

    # ── Libera a mesa ──
    mesa.status = "livre"

    db.commit()     # tudo em uma transação — ou salva tudo ou não salva nada

    logger.info(
        f"Conta fechada | mesa {numero} | total=R${total:.2f} | "
        f"forma={forma} | troco=R${troco:.2f}"
    )

    # ── Impressão do cupom em background ──
    dados_cupom = {
        "mesa_numero":  numero,
        "pago_em":      agora,
        "valor_total":  total,
        "forma":        forma,
        "troco":        troco,
        "itens":        itens_cupom,
    }
    task = asyncio.create_task(_imprimir_cupom_background(dados_cupom))
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)

    # ── Notifica todas as telas que a mesa foi liberada ──
    await manager.broadcast_todos({
        "evento":       "mesa_liberada",
        "mesa_numero":  numero,
        "valor_total":  total,
        "forma":        forma,
    })

    return {
        "ok":          True,
        "mesa":        numero,
        "valor_total": total,
        "forma":       forma,
        "troco":       troco,
        "mensagem":    f"Conta fechada. Troco: R${troco:.2f}" if troco > 0 else "Conta fechada.",
    }
