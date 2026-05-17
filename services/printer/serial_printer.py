"""
Impressora via porta Serial (Bluetooth) — modo "serial".

Usada quando PRINTER_TYPE = "serial" no config.py.

Pré-requisitos para funcionar:
  1. Parear a impressora Knup KP-1025 via Bluetooth no Windows
     (Configurações → Bluetooth e Dispositivos → Adicionar dispositivo)
  2. Após o pareamento, o Windows cria uma porta COM virtual (ex: COM3, COM4)
  3. Descubra o número da porta:
     Gerenciador de Dispositivos → Portas (COM e LPT)
     Procure algo como "Bluetooth Serial Port (COM3)"
  4. Coloque esse número em PRINTER_PORT no config.py

Diferença entre modo "windows" e modo "serial":
  - windows: usa o driver Windows instalado (mais simples, precisa instalar driver)
  - serial:  comunicação direta via porta COM (mais universal, não precisa de driver específico)

A Knup KP-1025 funciona nos dois modos — escolha o que for mais fácil na sua situação.
"""

import logging

from .base import BasePrinter
from .receipt_builder import montar_ticket_cozinha, montar_cupom_cliente

logger = logging.getLogger(__name__)


class SerialPrinter(BasePrinter):
    """
    Impressora térmica via porta serial/Bluetooth usando python-escpos.
    """

    def __init__(self, port: str, baudrate: int = 9600):
        """
        Parâmetros:
            port:     Porta serial do Windows (ex: "COM3", "COM4")
                      Descubra no Gerenciador de Dispositivos.
            baudrate: Velocidade de comunicação em bits por segundo.
                      A Knup KP-1025 usa 9600 (padrão da maioria das térmicas).
                      Não altere a menos que a documentação da impressora indique.
        """
        self.port     = port
        self.baudrate = baudrate

    def _abrir_conexao(self):
        """
        Abre a conexão serial com a impressora.

        timeout=1.0 → se a impressora não responder em 1 segundo, desiste.
        Isso evita que o servidor trave esperando uma impressora que está desligada.
        """
        try:
            from escpos.printer import Serial
            return Serial(
                devfile=self.port,
                baudrate=self.baudrate,
                timeout=1.0,        # 1 segundo de timeout para não travar o sistema
            )
        except ImportError:
            logger.error(
                "Biblioteca 'python-escpos' não instalada. "
                "Execute: pip install python-escpos"
            )
            return None
        except Exception as e:
            logger.error(
                f"Não foi possível abrir a porta serial {self.port}: {e}\n"
                f"Verifique: 1) Impressora ligada e pareada via Bluetooth  "
                f"2) Porta correta em config.py (PRINTER_PORT)  "
                f"3) Nenhum outro programa usando a mesma porta"
            )
            return None

    def _imprimir_texto(self, texto: str) -> bool:
        """
        Abre a porta serial, envia o texto, corta o papel e fecha a porta.
        Retorna True se bem-sucedido, False se falhou.
        """
        printer = self._abrir_conexao()
        if printer is None:
            return False

        try:
            printer.text(texto)     # envia bytes do texto para a porta serial
            printer.cut()           # comando ESC/POS de corte de papel
            return True

        except Exception as e:
            logger.error(f"Erro durante a impressão (porta {self.port}): {e}")
            return False

        finally:
            try:
                printer.close()     # libera a porta serial para outros usos
            except Exception:
                pass

    def imprimir_pedido(self, dados: dict) -> bool:
        """Formata e imprime o ticket de cozinha via serial."""
        logger.info(
            f"Imprimindo ticket | pedido #{dados.get('pedido_id')} | "
            f"mesa {dados.get('mesa_numero')} | serial {self.port}"
        )
        ticket = montar_ticket_cozinha(dados)
        return self._imprimir_texto(ticket)

    def imprimir_cupom(self, dados: dict) -> bool:
        """Formata e imprime o cupom do cliente via serial."""
        logger.info(
            f"Imprimindo cupom | mesa {dados.get('mesa_numero')} | serial {self.port}"
        )
        cupom = montar_cupom_cliente(dados)
        return self._imprimir_texto(cupom)

    def verificar_status(self) -> dict:
        """Tenta abrir e fechar a porta serial para verificar disponibilidade."""
        printer = self._abrir_conexao()
        if printer is not None:
            try:
                printer.close()
            except Exception:
                pass
            return {
                "online":   True,
                "mensagem": f"Porta {self.port} disponível e respondendo.",
            }
        return {
            "online":   False,
            "mensagem": f"Não foi possível conectar na porta {self.port} "
                        f"@ {self.baudrate} baud. Verifique config.py e o Bluetooth.",
        }
