"""
Impressora Nula — modo "none".

Usada quando PRINTER_TYPE = "none" no config.py.

O que ela faz?
  Em vez de enviar comandos para uma impressora física,
  ela apenas escreve o conteúdo do cupom/ticket no log do servidor.

Quando usar?
  - Durante o desenvolvimento/testes (sem impressora conectada)
  - Quando a impressora estiver em manutenção
  - Para verificar se o conteúdo do cupom está correto sem gastar papel

Como ver o log?
  O servidor exibe as mensagens de log no terminal onde você rodou
  o uvicorn. Procure por "[IMPRESSORA DESATIVADA]".
"""

import logging

from .base import BasePrinter
from .receipt_builder import montar_ticket_cozinha, montar_cupom_cliente

logger = logging.getLogger(__name__)


class NullPrinter(BasePrinter):
    """
    Implementação da impressora que não imprime nada fisicamente.
    Registra o conteúdo no log em vez de enviar para a impressora.
    """

    def imprimir_pedido(self, dados: dict) -> bool:
        """Registra o ticket de cozinha no log do servidor."""
        ticket = montar_ticket_cozinha(dados)

        # Mostra no log o que teria sido impresso
        logger.info(
            f"[IMPRESSORA DESATIVADA] Ticket do pedido #{dados.get('pedido_id')}:\n"
            f"{ticket}"
        )

        # Retorna True porque do ponto de vista da lógica de negócio,
        # o "não imprimir" é um comportamento válido neste modo.
        return True

    def imprimir_cupom(self, dados: dict) -> bool:
        """Registra o cupom do cliente no log do servidor."""
        cupom = montar_cupom_cliente(dados)

        logger.info(
            f"[IMPRESSORA DESATIVADA] Cupom da mesa {dados.get('mesa_numero')}:\n"
            f"{cupom}"
        )
        return True

    def verificar_status(self) -> dict:
        """Informa que a impressora está desativada (não é um erro)."""
        return {
            "online":   False,
            "mensagem": "Impressora desativada (PRINTER_TYPE = 'none'). "
                        "Pedidos aparecem apenas no log do servidor.",
        }
