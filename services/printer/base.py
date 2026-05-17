"""
Contrato abstrato da impressora — padrão de projeto Strategy.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
POR QUE USAR UMA CLASSE ABSTRATA?
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Imagine que o código do router de pedidos faz:

    from services.printer.windows_printer import WindowsPrinter
    WindowsPrinter().imprimir_pedido(dados)

Se amanhã você trocar para Bluetooth, precisa caçar todos os lugares
onde importou WindowsPrinter e trocar. Péssimo.

Com a classe abstrata, o código dos routers faz apenas:

    from services.printer import get_printer
    get_printer().imprimir_pedido(dados)

A fábrica (factory.py) decide qual impressora usar.
O restante do sistema não sabe e não precisa saber.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
O QUE É UMA CLASSE ABSTRATA?
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ABC = Abstract Base Class. Uma classe que define a "forma" que as
subclasses devem ter, mas não implementa o comportamento por conta própria.

Se você tentar instanciar BasePrinter diretamente, vai receber erro.
Isso é intencional: só as subclasses concretas podem ser instanciadas.

Exemplo:
    BasePrinter()    # ← ERRO! Não pode.
    NullPrinter()    # ← OK. Implementa todos os métodos abstratos.
"""

from abc import ABC, abstractmethod


class BasePrinter(ABC):
    """
    Classe base para todos os tipos de impressora suportados.

    Qualquer nova impressora que você quiser adicionar no futuro
    precisa herdar desta classe e implementar os 3 métodos abaixo.
    """

    @abstractmethod
    def imprimir_pedido(self, dados: dict) -> bool:
        """
        Imprime o ticket de cozinha quando um novo pedido é registrado.

        Parâmetros:
            dados: dicionário com as informações do pedido.
                   Estrutura esperada:
                   {
                       "pedido_id":   42,
                       "mesa_numero": 5,
                       "criado_em":   datetime(...),
                       "itens": [
                           {"nome": "X-Bacon", "quantidade": 2, "observacao": "sem cebola"},
                           {"nome": "Coca-Cola Lata", "quantidade": 1, "observacao": ""},
                       ]
                   }

        Retorna:
            True  → impressão concluída com sucesso
            False → falha na impressão (o pedido continua salvo no banco)
        """

    @abstractmethod
    def imprimir_cupom(self, dados: dict) -> bool:
        """
        Imprime o cupom/recibo do cliente ao fechar a conta.

        Parâmetros:
            dados: dicionário com os dados do pagamento.
                   Estrutura esperada:
                   {
                       "mesa_numero":  5,
                       "pago_em":      datetime(...),
                       "valor_total":  89.50,
                       "forma":        "dinheiro",  # ou "pix", "cartao_credito", etc.
                       "troco":        10.50,
                       "itens": [
                           {"nome": "X-Bacon", "quantidade": 2, "preco_unitario": 28.00},
                       ]
                   }

        Retorna:
            True  → impressão concluída com sucesso
            False → falha na impressão
        """

    @abstractmethod
    def verificar_status(self) -> dict:
        """
        Verifica se a impressora está disponível e respondendo.

        Retorna um dicionário com:
            {
                "online":    True ou False,
                "mensagem":  "Descrição do status" (texto para exibir no admin)
            }
        """
