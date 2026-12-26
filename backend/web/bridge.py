"""网页在线版的后端入口：在浏览器的 Web Worker 内由 Pyodide 调用。

与桌面版共用 app 目录下的全部仿真、控制与统计代码，只替换三处：
没有扫描线程（由 Worker 定时调用 cycle）、数据库直接写入、请求不经过网络。
"""
from __future__ import annotations

import json
import re
import sqlite3
from concurrent.futures import Future
from types import SimpleNamespace

from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse

from app.api.routes import get_config, router
from app.runtime import Runtime
from app.services import recorder

DB = "/data/smartfactory.db"
recorder.HISTORY_KEEP_DAYS = 3       # 数据整体保存在浏览器中，只保留近三天


class DirectRecorder(recorder.Recorder):
    """单线程版本：写入先攒批，由周期任务或查询触发提交。"""

    def __init__(self, path: str) -> None:
        self.path = path
        self.rows: list[tuple] = []
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=MEMORY")
        self.conn.execute("PRAGMA synchronous=OFF")
        self.conn.executescript(recorder.SCHEMA)

    def run(self, sql: str, args: tuple = ()) -> None:
        self.rows.append((sql, args))

    def flush(self) -> None:
        if self.rows:
            rows, self.rows = self.rows, []
            self._commit(self.conn, rows)

    def close(self) -> None:
        self.flush()
        self.conn.close()

    def query(self, sql: str, args: tuple = ()) -> list[dict]:
        self.flush()
        return [dict(r) for r in self.conn.execute(sql, args)]

    def stream(self, sql: str):
        self.flush()
        yield from self.conn.execute(sql)


runtime: Runtime | None = None
request_ctx: Request | None = None


def _call(fn) -> Future:
    """单线程环境下两次扫描之间直接执行。"""
    f: Future = Future()
    try:
        f.set_result(fn())
    except Exception as e:
        f.set_exception(e)
    return f


def boot(publish, path: str = DB) -> None:
    global runtime, request_ctx
    runtime = Runtime(driver="virtual", db=DirectRecorder(path))
    runtime.publish = publish
    runtime.call = _call
    runtime.driver.start()
    request_ctx = Request(SimpleNamespace(state=SimpleNamespace(runtime=runtime)))
    runtime.step()                   # 先读一次输入映像，首个操作指令即可使用真实信号


def cycle(n: int) -> None:
    runtime.cycle(n * runtime.speed)


def overrun(n: int) -> None:
    runtime.overruns = n


def hello() -> list[str]:
    return runtime.full_state()


def preset() -> str:
    """产线配置与设备初始姿态，构建在线版时写成静态文件。"""
    return json.dumps(dict(config=get_config(request_ctx), frame=runtime.plant.frame()), ensure_ascii=False, separators=(",", ":"))


def flush() -> None:
    runtime._save_retain()
    runtime.db.flush()


async def request(method: str, url: str, body: str | None) -> str:
    """执行一次接口请求，返回 {status, body} 的 JSON 文本；下载类接口的 body 为 {filename, text}。"""
    try:
        r = await router.handle(request_ctx, method, url, json.loads(body) if body else None)
        status = 200
        if isinstance(r, StreamingResponse):
            name = re.search(r'filename="(.+?)"', r.headers.get("Content-Disposition", ""))
            r = dict(filename=name[1] if name else "export.csv", text="".join(r.content))
    except HTTPException as e:
        status, r = e.status_code, dict(detail=e.detail)
    except Exception as e:
        status, r = 500, dict(detail=f"程序异常：{type(e).__name__}: {e}")
    return json.dumps(dict(status=status, body=r), ensure_ascii=False)
