"""
Router de administração da impressora.

Expõe os endpoints que o painel admin usa para gerenciar a impressora
sem precisar reiniciar o servidor ou editar arquivos manualmente.

Endpoints disponíveis:
  GET  /api/impressora/status          → verifica se a impressora está online
  POST /api/impressora/teste           → imprime uma página de teste
  POST /api/impressora/reconfigurar    → troca tipo/porta/nome em tempo real
  GET  /api/impressora/fila            → lista cupons que falharam
  POST /api/impressora/fila/{id}/reimprimir → tenta reimprimir um job da fila
"""

import asyncio
import logging

import config
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services.printer import get_printer, reconfigurar_printer, get_fila_falhas
from services.printer.factory import remover_da_fila

logger = logging.getLogger(__name__)

# prefix="/api/impressora" significa que todas as rotas começam com /api/impressora
router = APIRouter(prefix="/api/impressora", tags=["impressora"])


# ─── Schema para reconfiguração ───────────────────────────────────────────────

class ReconfigurarRequest(BaseModel):
    """Dados necessários para reconfigurar a impressora via API."""
    tipo:     str           # "windows", "serial" ou "none"
    nome:     str = ""      # nome da impressora Windows (só para tipo="windows")
    porta:    str = ""      # porta COM (só para tipo="serial", ex: "COM3")
    baudrate: int = 9600    # velocidade serial (padrão Knup KP-1025)


# ─── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/status")
def status_impressora():
    """
    Verifica se a impressora está disponível e retorna informações de status.

    Retorna:
        {
            "online":    true ou false,
            "mensagem":  "Impressora disponível" ou mensagem de erro,
            "tipo":      "windows" / "serial" / "none"
        }
    """
    impressora = get_printer()
    status = impressora.verificar_status()
    status["tipo"] = getattr(config, "PRINTER_TYPE", "none")
    return status


@router.post("/teste")
async def imprimir_pagina_teste():
    """
    Imprime uma página de teste na impressora configurada.
    Útil para confirmar que a impressora está funcionando após instalar.

    Monta um "pedido de teste" fictício e usa o fluxo normal de impressão,
    garantindo que o mesmo código de produção seja testado.
    """
    impressora = get_printer()

    # Dados fictícios de teste — não são gravados no banco
    dados_teste = {
        "pedido_id":   0,
        "mesa_numero": "TESTE",
        "criado_em":   None,        # receipt_builder usa datetime.now() quando None
        "itens": [
            {"nome": "-- Pagina de Teste --", "quantidade": 1, "observacao": ""},
            {"nome": "Impressora OK",         "quantidade": 1, "observacao": ""},
        ],
    }

    # Roda em thread separada (I/O bloqueante não pode ficar na thread do asyncio)
    loop = asyncio.get_running_loop()
    sucesso = await loop.run_in_executor(
        None,
        impressora.imprimir_pedido,
        dados_teste,
    )

    if not sucesso:
        raise HTTPException(
            status_code=503,
            detail="Falha ao imprimir a página de teste. "
                   "Verifique se a impressora está ligada e configurada corretamente.",
        )

    return {"ok": True, "mensagem": "Página de teste enviada para a impressora."}


@router.post("/reconfigurar")
def reconfigurar(dados: ReconfigurarRequest):
    """
    Reconfigura a impressora em tempo real.

    Permite trocar o tipo, porta ou nome da impressora sem reiniciar o servidor.
    Ideal para quando você troca a impressora ou muda a porta Bluetooth.

    Corpo da requisição:
        {"tipo": "serial", "porta": "COM4", "baudrate": 9600}
        {"tipo": "windows", "nome": "Nova Impressora"}
        {"tipo": "none"}
    """
    # Valida o tipo antes de tentar reconfigurar
    tipos_validos = {"windows", "serial", "none"}
    if dados.tipo not in tipos_validos:
        raise HTTPException(
            status_code=400,
            detail=f"Tipo '{dados.tipo}' inválido. Valores aceitos: {tipos_validos}",
        )

    nova_impressora = reconfigurar_printer(
        tipo=dados.tipo,
        nome=dados.nome,
        porta=dados.porta,
        baudrate=dados.baudrate,
    )

    # Verifica o status da nova configuração
    status = nova_impressora.verificar_status()
    return {
        "ok":       True,
        "mensagem": f"Impressora reconfigurada para tipo='{dados.tipo}'.",
        "status":   status,
    }


@router.get("/fila")
def listar_fila_falhas():
    """
    Lista todos os trabalhos de impressão que falharam e estão aguardando reimpressão.

    Retorna uma lista de jobs com:
        id, tipo ("pedido"/"cupom"), dados, data da falha, número de tentativas.
    """
    fila = get_fila_falhas()
    return {
        "total": len(fila),
        "jobs":  fila,
    }


@router.post("/fila/{job_id}/reimprimir")
async def reimprimir_job(job_id: int):
    """
    Tenta reimprimir um trabalho específico da fila de falhas.

    Se a reimpressão for bem-sucedida, remove o job da fila.
    Se falhar novamente, mantém na fila para tentar depois.

    Parâmetros:
        job_id: ID do job (retornado por GET /api/impressora/fila)
    """
    fila = get_fila_falhas()

    # Procura o job pelo ID
    job = next((j for j in fila if j["id"] == job_id), None)
    if not job:
        raise HTTPException(
            status_code=404,
            detail=f"Job #{job_id} não encontrado na fila de falhas.",
        )

    impressora = get_printer()
    tipo  = job["tipo"]
    dados = job["dados"]

    # Executa a reimpressão em thread separada (I/O bloqueante)
    loop = asyncio.get_running_loop()
    if tipo == "pedido":
        sucesso = await loop.run_in_executor(None, impressora.imprimir_pedido, dados)
    else:
        sucesso = await loop.run_in_executor(None, impressora.imprimir_cupom, dados)

    if sucesso:
        # Remove da fila após sucesso
        remover_da_fila(job_id)
        return {"ok": True, "mensagem": f"Job #{job_id} reimpresso e removido da fila."}
    else:
        return {
            "ok":       False,
            "mensagem": f"Reimpressão do job #{job_id} falhou novamente. "
                        f"Job permanece na fila.",
        }
