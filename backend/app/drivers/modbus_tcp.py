"""Modbus TCP 客户端驱动。

%I -> 离散输入(FC02)，%Q -> 线圈(FC15)，%IW -> 输入寄存器(FC04)，%QW -> 保持寄存器(FC16)。
地址见 plc/io_map.py 中每个变量的 index。
"""
from __future__ import annotations

from ..plc.io_map import AI, AO, DI, DO
from .base import PollingDriver


def span(tags) -> tuple[int, int]:
    lo = min(t.index for t in tags)
    return lo, max(t.index for t in tags) - lo + 1


class ModbusTcpDriver(PollingDriver):
    name, title = "modbus", "Modbus TCP"

    def __init__(self, host: str, port: int, unit: int = 1, period: float = 0.02) -> None:
        super().__init__(period)
        self.host, self.port, self.unit = host, port, unit
        self.client = None

    def open(self) -> None:
        try:
            from pymodbus.client import ModbusTcpClient
        except ImportError as e:
            raise RuntimeError("未安装 pymodbus，请执行 pip install -r backend/requirements-comm.txt") from e
        self.client = ModbusTcpClient(self.host, port=self.port, timeout=1)
        if not self.client.connect():
            raise ConnectionError(f"无法连接 {self.host}:{self.port}")

    def close(self) -> None:
        if self.client:
            self.client.close()

    @staticmethod
    def _ok(r):
        if r.isError():
            raise IOError(str(r))
        return r

    def exchange(self, q: dict, qw: dict) -> tuple[dict, dict]:
        c, u = self.client, self.unit
        lo, n = span(DO)
        bits = [False] * n
        for t in DO:
            bits[t.index - lo] = bool(q[t.name])
        lo2, n2 = span(AO)
        regs = [0] * n2
        for t in AO:
            regs[t.index - lo2] = int(qw[t.name]) & 0xFFFF
        # 先写数据字再写控制位，保证任务参数先于启动信号到达
        self._ok(c.write_registers(lo2, regs, device_id=u))
        self._ok(c.write_coils(lo, bits, device_id=u))
        lo, n = span(DI)
        rb = self._ok(c.read_discrete_inputs(lo, count=n, device_id=u)).bits
        lo2, n2 = span(AI)
        rr = self._ok(c.read_input_registers(lo2, count=n2, device_id=u)).registers
        i = {t.name: bool(rb[t.index - lo]) for t in DI}
        iw = {t.name: rr[t.index - lo2] - (65536 if rr[t.index - lo2] > 32767 else 0) for t in AI}
        return i, iw
