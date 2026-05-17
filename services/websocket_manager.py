"""
Gerenciador de conexões WebSocket.

O que são WebSockets?
  HTTP normal: o navegador pergunta → o servidor responde. Fim.
  WebSocket:   a conexão fica ABERTA. O servidor pode enviar dados
               a qualquer momento, sem o navegador precisar perguntar.

Por que usamos isso aqui?
  Quando o atendente faz um pedido, a tela da cozinha precisa atualizar
  imediatamente, sem o cozinheiro ficar apertando F5.
  Com WebSocket isso acontece em tempo real.

Como funciona o sistema de "salas" (rooms)?
  Cada tela se conecta numa sala:
    - Tela da cozinha  → sala "cozinha"
    - Tela do admin    → sala "admin"
    - Tela do atendente→ sala "atendente"
    - Tela do caixa    → sala "caixa"

  Quando um pedido chega, mandamos a mensagem só para a sala "cozinha".
  Assim cada tela recebe apenas o que é relevante para ela.
"""

import json
import logging
from typing import Dict, List

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Gerencia todas as conexões WebSocket ativas, organizadas por sala.
    """

    def __init__(self):
        # Dicionário que guarda as conexões ativas por sala.
        # Exemplo após 3 conexões:
        #   {
        #     "cozinha":   [<WebSocket do tablet 1>, <WebSocket do tablet 2>],
        #     "admin":     [<WebSocket do PC do gerente>],
        #   }
        self.active_connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, room: str) -> None:
        """
        Aceita a conexão WebSocket e registra ela na sala correta.
        Chamado automaticamente quando um cliente abre a página.
        """
        await websocket.accept()    # confirma a conexão com o navegador

        # Cria a sala se ainda não existir
        if room not in self.active_connections:
            self.active_connections[room] = []

        self.active_connections[room].append(websocket)
        logger.info(
            f"Nova conexão WebSocket | sala='{room}' | "
            f"total na sala: {len(self.active_connections[room])}"
        )

    def disconnect(self, websocket: WebSocket, room: str) -> None:
        """
        Remove a conexão quando o cliente fecha o navegador ou perde a internet.
        Chamado automaticamente pelo handler de WebSocketDisconnect em main.py.
        """
        if room in self.active_connections:
            # remove() não quebra se o item não estiver na lista (por segurança)
            try:
                self.active_connections[room].remove(websocket)
            except ValueError:
                pass
        logger.info(f"Conexão encerrada | sala='{room}'")

    async def broadcast(self, mensagem: dict, room: str) -> None:
        """
        Envia uma mensagem para TODOS os clientes de uma sala específica.

        Se algum cliente tiver perdido a conexão mas ainda não foi removido,
        o erro é ignorado e o broadcast continua para os demais.

        Parâmetros:
            mensagem: dicionário que será convertido para JSON
                      Ex: {"evento": "novo_pedido", "mesa": 5}
            room:     nome da sala que deve receber a mensagem
        """
        # list() tira uma cópia do snapshot atual da lista.
        # Por quê? O `await ws.send_text()` suspende este coroutine e cede controle
        # ao event loop. Nesse intervalo, outro coroutine (o handler do WebSocket)
        # pode chamar manager.disconnect(), que remove um item da lista original.
        # Iterar sobre a referência direta causaria RuntimeError: list changed size
        # during iteration. Copiar a lista evita isso.
        conexoes = list(self.active_connections.get(room, []))
        texto_json = json.dumps(mensagem, ensure_ascii=False)  # converte dict → string JSON

        for ws in conexoes:
            try:
                await ws.send_text(texto_json)
            except Exception as e:
                # Não interrompe o broadcast por causa de uma conexão ruim
                logger.warning(f"Falha ao enviar para cliente na sala '{room}': {e}")

    async def broadcast_todos(self, mensagem: dict) -> None:
        """
        Envia uma mensagem para TODAS as salas.
        Útil para eventos que afetam todas as telas (ex: item do cardápio desativado).
        """
        for sala in list(self.active_connections.keys()):   # list() evita erro se dict mudar durante o loop
            await self.broadcast(mensagem, sala)


# ─── Instância global ─────────────────────────────────────────────────────────
# Esta variável é importada em main.py e nos routers.
# Por ser uma instância do módulo, ela é criada uma vez e reutilizada em toda a app.
manager = ConnectionManager()
