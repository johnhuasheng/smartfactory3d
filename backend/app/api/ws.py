"""WebSocket 广播：扫描线程产生消息，转交给事件循环后分发到各客户端。"""
from __future__ import annotations

import asyncio
from collections import deque

from fastapi import WebSocket, WebSocketDisconnect

QUEUE_MAX = 60
REPLACEABLE = ('{"t":"frame"', '{"t":"status"')      # 周期性消息，丢弃后下一条即可补上


class Client:
    """单个客户端的发送队列。积压时只丢弃周期性消息，任务、库存、参数等变更消息必达。"""

    def __init__(self, hello: list[str]) -> None:
        self.items: deque[str] = deque(hello)
        self.ready = asyncio.Event()
        self.ready.set()

    def put(self, msg: str) -> None:
        if len(self.items) >= QUEUE_MAX:
            old = next((i for i, m in enumerate(self.items) if m.startswith(REPLACEABLE)), None)
            if old is not None:
                del self.items[old]
            elif msg.startswith(REPLACEABLE):
                return
        self.items.append(msg)
        self.ready.set()

    async def get(self) -> str:
        while not self.items:
            self.ready.clear()
            await self.ready.wait()
        return self.items.popleft()


class Hub:
    def __init__(self) -> None:
        self.clients: set[Client] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    def publish(self, msg: str) -> None:
        """可在任意线程调用。"""
        if self.loop and self.clients:
            try:
                self.loop.call_soon_threadsafe(self._fanout, msg)
            except RuntimeError:              # 服务正在关闭，事件循环已停止
                pass

    def _fanout(self, msg: str) -> None:
        for c in self.clients:
            c.put(msg)

    async def serve(self, ws: WebSocket, hello: list[str]) -> None:
        await ws.accept()
        q = Client(hello)
        self.clients.add(q)

        async def reader() -> None:
            while True:
                await ws.receive_text()

        async def writer() -> None:
            while True:
                await ws.send_text(await q.get())

        tasks = [asyncio.create_task(reader()), asyncio.create_task(writer())]
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                if t.exception() and not isinstance(t.exception(), (WebSocketDisconnect, RuntimeError)):
                    raise t.exception()
        finally:
            self.clients.discard(q)
            for t in tasks:
                t.cancel()
