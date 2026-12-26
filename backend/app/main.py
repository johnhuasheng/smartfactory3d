"""SmartFactory 3D 后端入口。"""
from __future__ import annotations

import asyncio
import mimetypes
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .api.routes import router
from .api.ws import Hub
from .runtime import Runtime

# Windows 注册表可能把 .js 关联为 text/plain，导致浏览器拒绝加载模块脚本
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")


def create_app(runtime: Runtime | None = None) -> FastAPI:
    hub = Hub()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        r = runtime or Runtime()
        app.state.runtime = r
        hub.loop = asyncio.get_running_loop()
        r.publish = hub.publish
        r.start()
        yield
        hub.loop = None
        r.stop()

    app = FastAPI(title="SmartFactory 3D", version="1.0.0", lifespan=lifespan)
    app.include_router(router)

    @app.websocket("/ws")
    async def ws(sock: WebSocket) -> None:
        r: Runtime = app.state.runtime
        hello = await asyncio.wrap_future(r.call(r.full_state))
        await hub.serve(sock, hello)

    if config.WEB_DIST.exists():
        app.mount("/", StaticFiles(directory=config.WEB_DIST, html=True), name="web")
    else:
        @app.get("/", response_class=HTMLResponse)
        def missing() -> str:
            return "<meta charset=utf-8><p>前端尚未构建，请在 frontend 目录执行 npm install 与 npm run build。</p>"
    return app


app = create_app()
