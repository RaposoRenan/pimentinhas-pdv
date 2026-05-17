"""
Fábrica e Singleton da impressora + Fila de falhas de impressão.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PADRÃO FACTORY
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
A fábrica lê o config.py e decide qual classe de impressora usar:
  "windows" → WindowsPrinter
  "serial"  → SerialPrinter
  "none"    → NullPrinter (qualquer valor inválido também cai aqui)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PADRÃO SINGLETON
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
A instância da impressora é criada UMA ÚNICA VEZ e reutilizada.
Por quê? Abrir uma porta serial ou conexão Windows a cada pedido
seria lento e instável. Com Singleton, o objeto fica vivo pelo
tempo de vida do servidor.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FILA DE FALHAS (Passo 6 do plano)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Se a impressora falhar (sem papel, desconectada, erro de driver),
o trabalho de impressão é salvo numa fila em memória.
O operador pode ver a fila no painel admin e tentar reimprimir.
O pedido NÃO é cancelado por causa de falha na impressão.
"""

import logging
from datetime import datetime
from typing import Optional

import config  # importa PRINTER_TYPE, PRINTER_NAME, PRINTER_PORT, etc.
from .base import BasePrinter

logger = logging.getLogger(__name__)


# ─── Singleton ────────────────────────────────────────────────────────────────

# A instância global da impressora. None = ainda não foi criada.
_instancia: Optional[BasePrinter] = None


def get_printer() -> BasePrinter:
    """
    Retorna a instância da impressora (cria na primeira chamada, reutiliza nas demais).

    Esta é a função que os routers devem usar para acessar a impressora:
        from services.printer import get_printer
        impressora = get_printer()
        impressora.imprimir_pedido(dados)
    """
    global _instancia
    if _instancia is None:
        _instancia = _criar_printer()
    return _instancia


def _criar_printer() -> BasePrinter:
    """
    Lê as configurações do config.py e instancia a classe correta.

    Se PRINTER_TYPE tiver um valor inválido, loga um aviso e
    usa NullPrinter como fallback seguro — o servidor não quebra.
    """
    # getattr com valor padrão garante que funciona mesmo se alguém apagar a linha do config
    tipo: str = getattr(config, "PRINTER_TYPE", "none").strip().lower()

    if tipo == "windows":
        from .windows_printer import WindowsPrinter
        nome = getattr(config, "PRINTER_NAME", "").strip()
        if not nome:
            logger.warning(
                "PRINTER_TYPE='windows' mas PRINTER_NAME está vazio no config.py. "
                "Usando modo none como fallback."
            )
            return _criar_null()
        logger.info(f"Impressora Windows configurada: '{nome}'")
        return WindowsPrinter(printer_name=nome)

    elif tipo == "serial":
        from .serial_printer import SerialPrinter
        porta    = getattr(config, "PRINTER_PORT",     "").strip()
        baudrate = getattr(config, "PRINTER_BAUDRATE", 9600)
        if not porta:
            logger.warning(
                "PRINTER_TYPE='serial' mas PRINTER_PORT está vazio no config.py. "
                "Usando modo none como fallback."
            )
            return _criar_null()
        logger.info(f"Impressora Serial configurada: porta={porta} baud={baudrate}")
        return SerialPrinter(port=porta, baudrate=baudrate)

    elif tipo == "none":
        logger.info("Impressora desativada (PRINTER_TYPE='none'). Pedidos vão para o log.")
        return _criar_null()

    else:
        # Valor digitado errado no config.py — não derruba o servidor
        logger.error(
            f"PRINTER_TYPE='{tipo}' é inválido. "
            f"Valores aceitos: 'windows', 'serial', 'none'. "
            f"Usando modo none como fallback."
        )
        return _criar_null()


def _criar_null() -> BasePrinter:
    """Atalho para criar o NullPrinter."""
    from .null_printer import NullPrinter
    return NullPrinter()


def reconfigurar_printer(
    tipo: str,
    nome: str = "",
    porta: str = "",
    baudrate: int = 9600,
) -> BasePrinter:
    """
    Reconfigura a impressora em tempo real, sem precisar reiniciar o servidor.
    Chamada pelo endpoint POST /api/impressora/reconfigurar no painel admin.

    Parâmetros:
        tipo:     "windows", "serial" ou "none"
        nome:     nome da impressora Windows (só para tipo="windows")
        porta:    porta COM (só para tipo="serial")
        baudrate: velocidade serial (só para tipo="serial")

    Retorna:
        A nova instância da impressora (já configurada).
    """
    global _instancia

    # Atualiza as variáveis do módulo config em tempo real
    # Isso afeta todas as partes do sistema que leem config.PRINTER_TYPE, etc.
    config.PRINTER_TYPE     = tipo
    config.PRINTER_NAME     = nome
    config.PRINTER_PORT     = porta
    config.PRINTER_BAUDRATE = baudrate

    # Descarta a instância antiga e força recriação
    _instancia = None
    _instancia = _criar_printer()

    logger.info(f"Impressora reconfigurada via admin: tipo='{tipo}'")
    return _instancia


# ─── Fila de falhas de impressão (Passo 6 do plano) ──────────────────────────

# Lista em memória dos trabalhos de impressão que falharam.
# Cada item é um dicionário com os dados necessários para reimprimir.
_fila_falhas: list[dict] = []
_proximo_id_fila = 1  # ID incremental para identificar cada job na fila


def registrar_falha(tipo: str, dados: dict) -> dict:
    """
    Registra um trabalho de impressão que falhou na fila.

    Chamado pelos routers quando impressora.imprimir_pedido() ou
    impressora.imprimir_cupom() retorna False.

    Parâmetros:
        tipo:  "pedido" ou "cupom"
        dados: os mesmos dados que foram passados para a função de impressão
               (guardamos para poder tentar de novo depois)

    Retorna:
        O job registrado (com o ID gerado)
    """
    global _proximo_id_fila

    job = {
        "id":         _proximo_id_fila,
        "tipo":       tipo,
        "dados":      dados,
        "falhou_em":  datetime.now().isoformat(),
        "tentativas": 1,
    }
    _fila_falhas.append(job)
    _proximo_id_fila += 1

    logger.warning(
        f"Falha de impressão registrada na fila | id={job['id']} | "
        f"tipo={tipo} | mesa={dados.get('mesa_numero', dados.get('pedido_id', '?'))}"
    )
    return job


def get_fila_falhas() -> list[dict]:
    """
    Retorna uma cópia da fila de falhas para exibir no painel admin.
    Retorna cópia (não a lista original) para evitar modificações acidentais.
    """
    return list(_fila_falhas)


def remover_da_fila(job_id: int) -> bool:
    """
    Remove um job da fila após reimpressão bem-sucedida.

    Parâmetros:
        job_id: ID do job retornado por registrar_falha()

    Retorna:
        True se o job foi encontrado e removido, False se não existia.
    """
    global _fila_falhas
    tamanho_antes = len(_fila_falhas)
    _fila_falhas = [j for j in _fila_falhas if j["id"] != job_id]
    removeu = len(_fila_falhas) < tamanho_antes

    if removeu:
        logger.info(f"Job #{job_id} removido da fila de falhas após reimpressão.")
    return removeu
