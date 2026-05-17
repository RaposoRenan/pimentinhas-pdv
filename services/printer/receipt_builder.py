"""
Montador de cupons e tickets térmicos.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RESPONSABILIDADE ÚNICA
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Este módulo SÓ formata texto. Não sabe como imprimir.
Quem sabe imprimir são: NullPrinter, WindowsPrinter e SerialPrinter.

Por que separar?
  - Você pode alterar o layout do cupom sem tocar no driver da impressora
  - Você pode testar a formatação sem precisar de impressora física
  - Se o restaurante quiser um ticket de cozinha diferente do cupom
    do cliente, basta mudar a função correspondente aqui

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SOBRE O PAPEL TÉRMICO
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Impressora Knup KP-1025 usa papel de 80mm de largura.
Nessa largura, cabem aproximadamente 42 caracteres por linha
usando a fonte padrão (10 CPI = 10 caracteres por polegada).
"""

from datetime import datetime
from typing import List

import config  # importa RESTAURANT_NAME e outras configurações


# Largura máxima em número de caracteres (para papel 80mm)
LARGURA = 42


# ─── Funções auxiliares de formatação ────────────────────────────────────────

def _centralizar(texto: str) -> str:
    """Centraliza o texto dentro da largura do papel."""
    return texto.center(LARGURA)


def _linha_separadora(char: str = "-") -> str:
    """Cria uma linha horizontal cheia com o caractere dado."""
    return char * LARGURA


def _linha_esquerda_direita(esquerda: str, direita: str) -> str:
    """
    Coloca um texto à esquerda e outro à direita, preenchendo o meio com espaços.
    Garante que a linha não ultrapasse LARGURA caracteres.

    Exemplo:
        _linha_esquerda_direita("2x X-Bacon", "R$56,00")
        → "2x X-Bacon                    R$56,00"
    """
    # Trunca o texto da esquerda se for longo demais para caber com o da direita
    espaco_para_esquerda = LARGURA - len(direita) - 1
    if len(esquerda) > espaco_para_esquerda:
        esquerda = esquerda[:espaco_para_esquerda - 2] + ".."

    espacos = LARGURA - len(esquerda) - len(direita)
    return f"{esquerda}{' ' * max(espacos, 1)}{direita}"


def _formatar_moeda(valor: float) -> str:
    """
    Formata um número como valor em reais no padrão brasileiro.
    Exemplos:
        28.0    → "R$28,00"
        1234.5  → "R$1.234,50"
    """
    # f"{valor:,.2f}" usa vírgula como separador de milhar e ponto como decimal
    # depois trocamos: ponto→X, vírgula→ponto, X→vírgula
    formatado = f"{valor:,.2f}"
    formatado = formatado.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R${formatado}"


# ─── Funções públicas de montagem ─────────────────────────────────────────────

def montar_ticket_cozinha(dados: dict) -> str:
    """
    Monta o texto do ticket que vai para a impressora da cozinha.

    Este ticket NÃO mostra preços — a cozinha não precisa saber o valor.
    Mostra: número da mesa, ID do pedido, horário e itens com observações.

    Parâmetros:
        dados: {
            "pedido_id":   42,
            "mesa_numero": 5,
            "criado_em":   datetime(...),  # opcional, usa datetime.now() se ausente
            "itens": [
                {"nome": "X-Bacon", "quantidade": 2, "observacao": "sem cebola"},
            ]
        }

    Retorna:
        String multi-linha pronta para enviar à impressora.
    """
    linhas: List[str] = []

    # ── Cabeçalho ──
    linhas.append(_linha_separadora("="))
    linhas.append(_centralizar("*** COZINHA ***"))
    linhas.append(_linha_separadora("="))

    # Número da mesa e ID do pedido na mesma linha
    linhas.append(
        f"Mesa: {dados.get('mesa_numero', '?'):<6}  "
        f"Pedido: #{dados.get('pedido_id', '?')}"
    )

    # Data e hora em que o pedido foi feito
    criado_em = dados.get("criado_em", datetime.now())
    if isinstance(criado_em, datetime):
        linhas.append(f"Hora: {criado_em.strftime('%d/%m/%Y  %H:%M:%S')}")

    linhas.append(_linha_separadora())

    # ── Itens ──
    linhas.append("ITENS DO PEDIDO:")
    linhas.append("")  # linha em branco para respirar

    itens = dados.get("itens", [])
    if itens:
        for item in itens:
            qtd  = item.get("quantidade", 1)
            nome = item.get("nome", "Item desconhecido")
            obs  = item.get("observacao", "").strip()

            # Linha principal: "  2x X-Bacon"
            linhas.append(f"  {qtd}x {nome}")

            # Observação logo abaixo, indentada com ">"
            if obs:
                linhas.append(f"     >> {obs}")
    else:
        linhas.append("  (nenhum item)")

    # ── Rodapé ──
    linhas.append("")
    linhas.append(_linha_separadora("="))
    linhas.append("")   # espaço em branco antes do corte do papel

    return "\n".join(linhas)


def montar_cupom_cliente(dados: dict) -> str:
    """
    Monta o cupom completo do cliente com todos os itens, total e forma de pagamento.

    Este é o comprovante que o cliente recebe ao pagar a conta.

    Parâmetros:
        dados: {
            "mesa_numero":  5,
            "pago_em":      datetime(...),  # opcional
            "valor_total":  89.50,
            "forma":        "dinheiro",     # "pix", "cartao_credito", "cartao_debito"
            "troco":        10.50,          # 0.0 se não for dinheiro
            "itens": [
                {"nome": "X-Bacon", "quantidade": 2, "preco_unitario": 28.00},
            ]
        }

    Retorna:
        String multi-linha pronta para enviar à impressora.
    """
    linhas: List[str] = []

    # ── Cabeçalho do restaurante ──
    linhas.append(_linha_separadora("="))
    linhas.append(_centralizar(config.RESTAURANT_NAME))
    linhas.append(_centralizar("Obrigado pela preferência!"))
    linhas.append(_linha_separadora("="))

    # Data/hora do pagamento e número da mesa
    pago_em = dados.get("pago_em", datetime.now())
    if isinstance(pago_em, datetime):
        linhas.append(f"Data:  {pago_em.strftime('%d/%m/%Y  %H:%M')}")
    linhas.append(f"Mesa:  {dados.get('mesa_numero', '?')}")
    linhas.append(_linha_separadora())

    # ── Itens consumidos ──
    linhas.append("ITENS:")
    linhas.append("")

    itens = dados.get("itens", [])
    for item in itens:
        qtd         = item.get("quantidade", 1)
        nome        = item.get("nome", "Item")
        preco_unit  = item.get("preco_unitario", 0.0)
        subtotal    = qtd * preco_unit

        descricao = f"{qtd}x {nome}"
        linhas.append(_linha_esquerda_direita(descricao, _formatar_moeda(subtotal)))

    linhas.append("")
    linhas.append(_linha_separadora())

    # ── Totais ──
    total = dados.get("valor_total", 0.0)
    linhas.append(_linha_esquerda_direita("TOTAL", _formatar_moeda(total)))

    # Forma de pagamento: converte "cartao_credito" → "Cartao Credito"
    forma_raw = dados.get("forma", "")
    forma_exibir = forma_raw.replace("_", " ").title()
    linhas.append(_linha_esquerda_direita("Pagamento", forma_exibir))

    # Troco só aparece quando o pagamento é em dinheiro e há troco
    troco = dados.get("troco", 0.0)
    if troco and troco > 0:
        linhas.append(_linha_esquerda_direita("Troco", _formatar_moeda(troco)))

    # ── Rodapé ──
    linhas.append(_linha_separadora("="))
    linhas.append(_centralizar("Volte sempre!"))
    linhas.append("")   # espaço antes do corte
    linhas.append("")

    return "\n".join(linhas)


def montar_pagina_teste() -> str:
    """
    Gera uma página de teste simples para verificar se a impressora está funcionando.
    Chamada pelo endpoint POST /api/impressora/teste no painel admin.
    """
    linhas: List[str] = []

    linhas.append(_linha_separadora("="))
    linhas.append(_centralizar(config.RESTAURANT_NAME))
    linhas.append(_centralizar("[ PAGINA DE TESTE ]"))
    linhas.append(_linha_separadora("="))
    linhas.append("")
    linhas.append(f"Data/Hora: {datetime.now().strftime('%d/%m/%Y  %H:%M:%S')}")
    linhas.append("")
    linhas.append("Impressora configurada e funcionando!")
    linhas.append("")

    # Imprime todos os caracteres para verificar encoding
    linhas.append("Caracteres: A B C 1 2 3 ! @ # $ %")
    linhas.append("Acentos:    a e i o u á é í ó ú ã")
    linhas.append("")
    linhas.append(_linha_separadora("="))
    linhas.append("")
    linhas.append("")

    return "\n".join(linhas)
