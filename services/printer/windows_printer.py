"""
Impressora via driver Windows — modo "windows".

Usada quando PRINTER_TYPE = "windows" no config.py.

Pré-requisitos para funcionar:
  1. Instale o driver da Knup KP-1025 no Windows
     (baixe em https://www.knup.com.br/suporte)
  2. Abra "Dispositivos e Impressoras" e confirme que a impressora aparece
  3. Copie o nome EXATO da impressora para PRINTER_NAME no config.py
     (exemplo: "KNUP KP-1025" ou "Impressora Térmica")

Como funciona por baixo dos panos:
  A biblioteca python-escpos se comunica com o driver Windows
  via Win32Raw — o mesmo mecanismo que outros softwares de PDV usam.
  Os comandos ESC/POS (linguagem das impressoras térmicas) são enviados
  diretamente para o driver, que os repassa para a impressora.
"""

import logging

from .base import BasePrinter
from .receipt_builder import montar_ticket_cozinha, montar_cupom_cliente

logger = logging.getLogger(__name__)


class WindowsPrinter(BasePrinter):
    """
    Impressora térmica usando o driver Windows (Win32Raw via python-escpos).
    """

    def __init__(self, printer_name: str):
        """
        Parâmetros:
            printer_name: nome da impressora EXATAMENTE como aparece em
                          "Painel de Controle → Dispositivos e Impressoras"
        """
        self.printer_name = printer_name

    def _abrir_conexao(self):
        """
        Tenta abrir a conexão com a impressora Windows.

        O import do escpos fica aqui dentro (não no topo do arquivo)
        para que o servidor não quebre se a biblioteca não estiver instalada.
        Se falhar, retorna None.
        """
        try:
            from escpos.printer import Win32Raw
            return Win32Raw(self.printer_name)
        except ImportError:
            logger.error(
                "Biblioteca 'python-escpos' não instalada. "
                "Execute: pip install python-escpos"
            )
            return None
        except Exception as e:
            logger.error(
                f"Não foi possível conectar à impressora Windows '{self.printer_name}': {e}\n"
                f"Verifique: 1) Driver instalado  2) Nome correto no config.py  "
                f"3) Impressora ligada e online"
            )
            return None

    def _imprimir_texto(self, texto: str) -> bool:
        """
        Abre a conexão, envia o texto formatado, corta o papel e fecha a conexão.

        O bloco try/finally garante que a conexão seja fechada mesmo se
        houver erro durante a impressão.

        Retorna True se imprimiu com sucesso, False se houve qualquer erro.
        """
        printer = self._abrir_conexao()
        if printer is None:
            return False

        try:
            # Codificação latin-1 é a mais compatível com impressoras térmicas brasileiras
            printer.text(texto)     # envia o texto para a impressora
            printer.cut()           # aciona o corte automático do papel
            return True

        except Exception as e:
            logger.error(f"Erro durante a impressão (driver Windows): {e}")
            return False

        finally:
            # Sempre fecha a conexão, mesmo que tenha dado erro
            try:
                printer.close()
            except Exception:
                pass    # ignora erro ao fechar — já tratamos o principal

    def imprimir_pedido(self, dados: dict) -> bool:
        """Formata e imprime o ticket de cozinha."""
        logger.info(
            f"Imprimindo ticket | pedido #{dados.get('pedido_id')} | "
            f"mesa {dados.get('mesa_numero')} | driver Windows"
        )
        ticket = montar_ticket_cozinha(dados)
        return self._imprimir_texto(ticket)

    def imprimir_cupom(self, dados: dict) -> bool:
        """Formata e imprime o cupom do cliente."""
        logger.info(
            f"Imprimindo cupom | mesa {dados.get('mesa_numero')} | driver Windows"
        )
        cupom = montar_cupom_cliente(dados)
        return self._imprimir_texto(cupom)

    def verificar_status(self) -> dict:
        """
        Tenta abrir e fechar a conexão para verificar se a impressora está disponível.
        Não imprime nada — só testa a conectividade.
        """
        printer = self._abrir_conexao()
        if printer is not None:
            try:
                printer.close()
            except Exception:
                pass
            return {
                "online":   True,
                "mensagem": f"Impressora '{self.printer_name}' encontrada e disponível.",
            }
        return {
            "online":   False,
            "mensagem": f"Impressora '{self.printer_name}' não encontrada. "
                        f"Verifique o driver e o nome em config.py.",
        }
