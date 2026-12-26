"""I/O 驱动接口。PLC 运行时只依赖这两个方法，更换硬件时实现同样的接口即可。"""
from __future__ import annotations

import threading
import time
from abc import ABC, abstractmethod

from ..plc import io_map


class IODriver(ABC):
    name = "base"
    title = ""
    external = True           # 是否连接外部硬件

    def start(self) -> None: ...

    def stop(self) -> None: ...

    @abstractmethod
    def read(self, i: dict, iw: dict) -> None:
        """刷新输入映像。必须立即返回，不允许阻塞扫描周期。"""

    @abstractmethod
    def write(self, q: dict, qw: dict) -> None:
        """写出输出映像。必须立即返回。"""

    def status(self) -> dict:
        return dict(name=self.name, title=self.title, external=self.external, connected=True, detail="")


class PollingDriver(IODriver):
    """通讯类驱动公共部分：独立线程轮询，扫描线程只交换内存映像。

    通讯中断时输入映像清零，急停回路（常闭）随之断开，产线按故障安全原则停机。
    """

    def __init__(self, period: float = 0.02) -> None:
        self.period = period
        self.i, self.iw = io_map.zero_inputs()
        self.q, self.qw = io_map.zero_outputs()
        self.lock = threading.Lock()
        self.connected = False
        self.detail = "未连接"
        self.cycle_ms = 0.0
        self._run = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._run.set()
        self._thread = threading.Thread(target=self._loop, name=f"io-{self.name}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._run.clear()
        if self._thread:
            self._thread.join(3)

    def read(self, i: dict, iw: dict) -> None:
        with self.lock:
            i.update(self.i)
            iw.update(self.iw)

    def write(self, q: dict, qw: dict) -> None:
        with self.lock:
            self.q.update(q)
            self.qw.update(qw)

    def _loop(self) -> None:
        while self._run.is_set():
            try:
                self.open()
                self.connected, self.detail = True, "通讯正常"
                while self._run.is_set():
                    t0 = time.perf_counter()
                    with self.lock:
                        q, qw = dict(self.q), dict(self.qw)
                    i, iw = self.exchange(q, qw)
                    with self.lock:
                        self.i, self.iw = i, iw
                    self.cycle_ms = (time.perf_counter() - t0) * 1000
                    time.sleep(max(0.001, self.period - self.cycle_ms / 1000))
            except Exception as e:  # 通讯异常：清零输入并定时重连
                self.connected, self.detail = False, f"通讯中断：{e}"[:120]
                with self.lock:
                    self.i, self.iw = io_map.zero_inputs()
            finally:
                try:
                    self.close()
                except Exception:
                    pass
            if self._run.is_set():
                time.sleep(1.0)

    @abstractmethod
    def open(self) -> None: ...

    @abstractmethod
    def close(self) -> None: ...

    @abstractmethod
    def exchange(self, q: dict, qw: dict) -> tuple[dict, dict]:
        """写出输出并读回输入，完成一次通讯循环。"""

    def status(self) -> dict:
        return dict(name=self.name, title=self.title, external=True, connected=self.connected,
                    detail=self.detail, cycle_ms=round(self.cycle_ms, 1))
