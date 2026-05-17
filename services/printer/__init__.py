# Pacote do serviço de impressora.
# Expõe apenas o necessário para o resto da aplicação.
#
# Uso típico em qualquer router:
#   from services.printer import get_printer
#   impressora = get_printer()
#   impressora.imprimir_pedido(dados)

from .factory import get_printer, reconfigurar_printer, registrar_falha, get_fila_falhas
from .base import BasePrinter

__all__ = ["get_printer", "reconfigurar_printer", "registrar_falha", "get_fila_falhas", "BasePrinter"]
