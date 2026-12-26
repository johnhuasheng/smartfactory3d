"""网页在线版使用的精简替身：实现 app/api/routes.py 用到的 FastAPI 子集。

浏览器内没有网络服务，请求由 bridge.py 直接交给路由函数，因此只需要路由匹配、参数解析与校验。
行为与真实 FastAPI 的一致性由 tests/test_web.py 核对。
"""
from __future__ import annotations

import inspect
import re
from typing import get_type_hints
from urllib.parse import parse_qsl, unquote, urlsplit

from pydantic import BaseModel, ValidationError, convert


class HTTPException(Exception):
    def __init__(self, status_code: int, detail: str = "") -> None:
        super().__init__(detail)
        self.status_code, self.detail = status_code, detail


class Request:
    def __init__(self, app) -> None:
        self.app = app


class APIRouter:
    def __init__(self, prefix: str = "") -> None:
        self.prefix = prefix
        self.routes: list[tuple] = []

    def _add(self, method: str, path: str):
        def wrap(fn):
            rx = "".join(f"(?P<{p[1:-1]}>[^/]+)" if p.startswith("{") else re.escape(p) for p in re.split(r"(\{\w+\})", self.prefix + path))
            self.routes.append((method, re.compile(rx + "$"), fn))
            return fn
        return wrap

    def get(self, path: str):
        return self._add("GET", path)

    def post(self, path: str):
        return self._add("POST", path)

    def put(self, path: str):
        return self._add("PUT", path)

    async def handle(self, req: Request, method: str, url: str, body):
        """返回路由函数的结果；找不到路由或参数不符时抛出 HTTPException。"""
        parts = urlsplit(url)
        for m, rx, fn in self.routes:
            hit = m == method and rx.match(parts.path)
            if not hit:
                continue
            try:
                kw = self._bind(fn, req, {k: unquote(v) for k, v in hit.groupdict().items()}, dict(parse_qsl(parts.query)), body)
            except ValidationError as e:
                raise HTTPException(422, [dict(msg=str(e))])
            r = fn(**kw)
            return await r if inspect.isawaitable(r) else r
        raise HTTPException(404, "Not Found")

    @staticmethod
    def _bind(fn, req: Request, path: dict, query: dict, body) -> dict:
        hints, kw = get_type_hints(fn), {}
        for name, p in inspect.signature(fn).parameters.items():
            tp = hints[name]
            if tp is Request:
                kw[name] = req
            elif name in path:
                kw[name] = convert(tp, path[name], text=True)
            elif getattr(tp, "__origin__", None) is dict or isinstance(tp, type) and issubclass(tp, BaseModel):
                kw[name] = convert(tp, body)
            elif name in query:
                kw[name] = convert(tp, query[name], text=True)
            elif p.default is not p.empty:
                kw[name] = p.default
            else:
                raise ValidationError(f"缺少参数 {name}")
        return kw
