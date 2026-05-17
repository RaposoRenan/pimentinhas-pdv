"""
Configurações centrais do sistema Pimentinhas Lanches.

Como usar:
  Em qualquer arquivo Python do projeto, importe assim:
      import config
      print(config.RESTAURANT_NAME)   # "Pimentinhas Lanches"

Este arquivo está dividido em duas seções:
  1. Configurações do Restaurante  (raramente mudam)
  2. Configurações da Impressora   (mudam conforme o hardware)
"""

# ╔══════════════════════════════════════════════════════════════╗
# ║              SEÇÃO 1 — CONFIGURAÇÕES DO RESTAURANTE         ║
# ╚══════════════════════════════════════════════════════════════╝

# Nome do restaurante — aparece no cabeçalho dos cupons impressos
RESTAURANT_NAME: str = "Pimentinhas Lanches"

# Quantidade de mesas que o sistema cria automaticamente no primeiro uso
NUM_MESAS: int = 50


# ╔══════════════════════════════════════════════════════════════╗
# ║              SEÇÃO 2 — CONFIGURAÇÕES DA IMPRESSORA          ║
# ╚══════════════════════════════════════════════════════════════╝
#
# PRINTER_TYPE — escolha UM dos três modos abaixo:
# ┌──────────┬─────────────────────────────────────────────────┐
# │ "none"   │ Sem impressora. Pedidos aparecem só no log.     │
# │          │ Use durante desenvolvimento/testes.             │
# ├──────────┼─────────────────────────────────────────────────┤
# │ "windows"│ Usa o driver Windows.                           │
# │          │ Instale o driver da KP-1025 primeiro.           │
# │          │ Configure PRINTER_NAME com o nome exato.        │
# ├──────────┼─────────────────────────────────────────────────┤
# │ "serial" │ Bluetooth via porta COM (sem driver específico).│
# │          │ Pareia a impressora via Bluetooth do Windows.   │
# │          │ Configure PRINTER_PORT com a porta gerada.      │
# └──────────┴─────────────────────────────────────────────────┘

PRINTER_TYPE: str = "none"

# ── Configurações para modo "windows" ─────────────────────────────────────────
#
# Nome EXATO da impressora como aparece em:
#   Painel de Controle → Dispositivos e Impressoras
# Exemplo: "KNUP KP-1025" ou "Impressora Termica USB"
#
PRINTER_NAME: str = "Knup KP-1025"

# ── Configurações para modo "serial" ──────────────────────────────────────────
#
# Como descobrir a porta COM:
#   Gerenciador de Dispositivos → Portas (COM e LPT)
#   Procure "Bluetooth Serial Port" ou "Standard Serial over Bluetooth"
#   Exemplo: "COM3", "COM4", "COM5"
#
PRINTER_PORT: str = "COM3"

#
# Velocidade de comunicação em bits por segundo (baud rate).
# A Knup KP-1025 usa 9600. Não altere a menos que a documentação indique.
#
PRINTER_BAUDRATE: int = 9600
