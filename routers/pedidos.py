"""
Rotas de pedidos — o coração do sistema.

POST   /api/pedidos              → registra um novo pedido + imprime ticket de cozinha
GET    /api/pedidos              → lista pedidos (com filtro opcional por status)
PATCH  /api/pedidos/{id}/status  → atualiza o status de um pedido (cozinha usa isso)
DELETE /api/pedidos/{id}         → cancela um pedido

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
INTEGRAÇÃO COM A IMPRESSORA (Passo 8 do plano)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Quando um pedido é criado, a impressão do ticket de cozinha
acontece de forma ASSÍNCRONA (em background), ou seja:

  1. O pedido é salvo no banco
  2. A resposta já é enviada para o atendente ("pedido criado!")
  3. Em paralelo, a impressão acontece numa thread separada

Isso garante que uma impressora lenta ou travada não cause
atraso na tela do atendente. Se a impressão falhar, o pedido
é guardado na fila de falhas para reimprimir depois.
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional, Set

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from database import get_db
from models import Mesa, Pedido, ItemPedido, ItemCardapio
from schemas import PedidoCreate, PedidoStatusUpdate
from services.printer import get_printer, registrar_falha
from services.websocket_manager import manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/pedidos", tags=["pedidos"])

# Status válidos na ordem do ciclo de vida de um pedido
STATUS_VALIDOS = {"aberto", "em_preparo", "pronto", "pago", "cancelado"}

# Mantemos referências às tasks de background para evitar garbage collection prematuro.
# Python 3.12+ emite DeprecationWarning se create_task() não tiver referência salva.
_background_tasks: Set[asyncio.Task] = set()


async def _imprimir_ticket_background(pedido_id: int, mesa_numero: int, itens: list):
    """
    Executa a impressão do ticket de cozinha em background.

    Por que "async" + "run_in_executor"?
      A impressão (serial ou Windows) é uma operação bloqueante — ela trava a
      thread enquanto espera a impressora responder.
      run_in_executor roda essa operação em uma thread separada do pool,
      enquanto o servidor continua livre para atender outras requisições.
    """
    dados_impressao = {
        "pedido_id":   pedido_id,
        "mesa_numero": mesa_numero,
        "criado_em":   datetime.now(),
        "itens":       itens,
    }

    impressora = get_printer()
    # get_running_loop() é o correto dentro de funções async — get_event_loop()
    # está depreciado em Python 3.10+ quando usado dentro de coroutines.
    loop = asyncio.get_running_loop()

    try:
        # run_in_executor(None, func, arg) → roda func(arg) em thread separada
        sucesso = await loop.run_in_executor(
            None,
            impressora.imprimir_pedido,
            dados_impressao,
        )

        if not sucesso:
            # Impressora falhou — guarda na fila para tentar depois
            registrar_falha("pedido", dados_impressao)
            logger.warning(
                f"Ticket do pedido #{pedido_id} falhou. Registrado na fila de falhas."
            )

    except Exception as e:
        # Erro inesperado — nunca pode derrubar o servidor por causa da impressora
        registrar_falha("pedido", dados_impressao)
        logger.error(f"Erro inesperado ao imprimir ticket do pedido #{pedido_id}: {e}")


@router.post("")
async def criar_pedido(dados: PedidoCreate, db: Session = Depends(get_db)):
    """
    Registra um novo pedido para uma mesa.

    Fluxo:
      1. Valida que a mesa existe
      2. Cria o Pedido no banco
      3. Cria um ItemPedido para cada item solicitado
      4. Marca a mesa como "ocupada"
      5. Dispara a impressão do ticket (em background, não bloqueia)
      6. Notifica a tela da cozinha via WebSocket
      7. Retorna o ID do pedido criado

    Corpo da requisição:
        {
            "mesa_numero": 5,
            "itens": [
                {"item_id": 1, "quantidade": 2, "observacao": "sem cebola"},
                {"item_id": 8, "quantidade": 1, "observacao": ""}
            ]
        }
    """
    # ── Valida a mesa ──
    mesa = db.query(Mesa).filter(Mesa.numero == dados.mesa_numero).first()
    if not mesa:
        raise HTTPException(
            status_code=404,
            detail=f"Mesa {dados.mesa_numero} não encontrada.",
        )

    if not dados.itens:
        raise HTTPException(
            status_code=400,
            detail="O pedido precisa ter pelo menos um item.",
        )

    # ── Cria o pedido ──
    pedido = Pedido(mesa_id=mesa.id, status="aberto")
    db.add(pedido)
    db.flush()      # flush gera o ID do pedido sem fazer commit ainda

    # ── Adiciona os itens ──
    itens_para_impressao = []   # usaremos depois para o ticket da cozinha

    for item_dados in dados.itens:
        # Busca o item no cardápio para pegar o preço atual
        item_cardapio = db.query(ItemCardapio).filter(
            ItemCardapio.id == item_dados.item_id
        ).first()

        if not item_cardapio:
            db.rollback()       # desfaz tudo se um item não existir
            raise HTTPException(
                status_code=404,
                detail=f"Item #{item_dados.item_id} não encontrado no cardápio.",
            )

        if not item_cardapio.disponivel:
            db.rollback()
            raise HTTPException(
                status_code=400,
                detail=f"Item '{item_cardapio.nome}' está indisponível no momento.",
            )

        # Salva o preço ATUAL no pedido (snapshot) — se o preço mudar amanhã,
        # o histórico do pedido continua correto
        item_pedido = ItemPedido(
            pedido_id=pedido.id,
            item_id=item_dados.item_id,
            quantidade=item_dados.quantidade,
            observacao=item_dados.observacao,
            preco_unitario=item_cardapio.preco,     # snapshot do preço atual
        )
        db.add(item_pedido)

        itens_para_impressao.append({
            "nome":       item_cardapio.nome,
            "quantidade": item_dados.quantidade,
            "observacao": item_dados.observacao,
        })

    # ── Atualiza o status da mesa ──
    mesa.status = "ocupada"

    db.commit()     # salva pedido + itens + status da mesa em uma transação

    logger.info(
        f"Pedido #{pedido.id} criado | mesa {dados.mesa_numero} | "
        f"{len(itens_para_impressao)} item(s)"
    )

    # ── Impressão em background (não bloqueia a resposta) ──
    # Guardamos a referência no set para evitar GC prematuro (Python 3.12+).
    task = asyncio.create_task(
        _imprimir_ticket_background(pedido.id, dados.mesa_numero, itens_para_impressao)
    )
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)   # remove do set ao terminar

    # ── Notifica a cozinha via WebSocket ──
    await manager.broadcast(
        {
            "evento":      "novo_pedido",
            "pedido_id":   pedido.id,
            "mesa_numero": dados.mesa_numero,
            "itens":       itens_para_impressao,
        },
        room="cozinha",
    )

    # Notifica o admin também
    await manager.broadcast(
        {"evento": "novo_pedido", "pedido_id": pedido.id, "mesa_numero": dados.mesa_numero},
        room="admin",
    )

    return {
        "ok":       True,
        "pedido_id": pedido.id,
        "mesa":      dados.mesa_numero,
        "mensagem": "Pedido registrado com sucesso.",
    }


@router.get("")
def listar_pedidos(status: Optional[str] = None, db: Session = Depends(get_db)):
    """
    Lista todos os pedidos, com filtro opcional por status.

    Query param opcional:
        ?status=aberto        → só pedidos abertos
        ?status=em_preparo    → só pedidos em preparo
        (sem parâmetro)       → todos os pedidos ativos (exceto pago/cancelado)
    """
    query = db.query(Pedido)

    if status:
        if status not in STATUS_VALIDOS:
            raise HTTPException(
                status_code=400,
                detail=f"Status '{status}' inválido. Válidos: {STATUS_VALIDOS}",
            )
        query = query.filter(Pedido.status == status)
    else:
        # Por padrão, retorna apenas os pedidos que ainda precisam de ação
        query = query.filter(Pedido.status.notin_(["pago", "cancelado"]))

    pedidos = query.order_by(Pedido.criado_em.asc()).all()

    return [
        {
            "id":          p.id,
            "mesa_numero": p.mesa.numero,
            "status":      p.status,
            "criado_em":   p.criado_em.isoformat() if p.criado_em else None,
            "itens": [
                {
                    "nome":       i.item.nome,
                    "quantidade": i.quantidade,
                    "observacao": i.observacao,
                }
                for i in p.itens
            ],
        }
        for p in pedidos
    ]


@router.patch("/{pedido_id}/status")
async def atualizar_status(
    pedido_id: int,
    dados:     PedidoStatusUpdate,
    db:        Session = Depends(get_db),
):
    """
    Atualiza o status de um pedido.

    Usado principalmente pela tela da cozinha para marcar pedidos como
    "em_preparo" ou "pronto".

    Parâmetros:
        pedido_id: ID do pedido
        dados:     {"status": "em_preparo"}  ou  {"status": "pronto"}
    """
    if dados.status not in STATUS_VALIDOS:
        raise HTTPException(
            status_code=400,
            detail=f"Status '{dados.status}' inválido. Válidos: {STATUS_VALIDOS}",
        )

    pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail=f"Pedido #{pedido_id} não encontrado.")

    status_anterior = pedido.status
    pedido.status = dados.status
    db.commit()

    logger.info(f"Pedido #{pedido_id}: {status_anterior} → {dados.status}")

    # Notifica todas as telas que o status mudou
    await manager.broadcast_todos({
        "evento":    "pedido_atualizado",
        "pedido_id": pedido_id,
        "status":    dados.status,
    })

    return {"ok": True, "pedido_id": pedido_id, "status": dados.status}


@router.delete("/{pedido_id}")
async def cancelar_pedido(pedido_id: int, db: Session = Depends(get_db)):
    """
    Cancela um pedido (muda status para "cancelado").

    Não apaga o registro do banco — mantemos histórico de pedidos cancelados.
    Se todos os pedidos da mesa foram cancelados, libera a mesa.
    """
    pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail=f"Pedido #{pedido_id} não encontrado.")

    if pedido.status == "pago":
        raise HTTPException(
            status_code=400,
            detail="Pedido já pago — não é possível cancelar.",
        )

    if pedido.status == "cancelado":
        raise HTTPException(
            status_code=400,
            detail="Pedido já está cancelado.",
        )

    mesa = pedido.mesa
    pedido.status = "cancelado"

    # Se não sobrou nenhum pedido ativo para a mesa, libera a mesa
    pedidos_ativos_restantes = [
        p for p in mesa.pedidos
        if p.id != pedido_id and p.status not in ("pago", "cancelado")
    ]
    if not pedidos_ativos_restantes:
        mesa.status = "livre"
        logger.info(f"Mesa {mesa.numero} liberada (todos os pedidos cancelados/pagos).")

    db.commit()
    logger.info(f"Pedido #{pedido_id} cancelado.")

    await manager.broadcast_todos({
        "evento":    "pedido_cancelado",
        "pedido_id": pedido_id,
        "mesa_numero": mesa.numero,
    })

    return {"ok": True, "pedido_id": pedido_id, "mensagem": "Pedido cancelado."}
