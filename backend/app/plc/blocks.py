"""IEC 61131-3 风格的基本功能块：TON / TOF / CTU / R_TRIG。"""
from __future__ import annotations


class TON:
    """接通延时定时器。"""

    def __init__(self) -> None:
        self.et, self.q = 0.0, False

    def __call__(self, in_: bool, pt: float, dt: float) -> bool:
        self.et = min(pt, self.et + dt) if in_ else 0.0
        self.q = in_ and self.et >= pt
        return self.q


class TOF:
    """断开延时定时器。"""

    def __init__(self) -> None:
        self.et, self.q = 0.0, False

    def __call__(self, in_: bool, pt: float, dt: float) -> bool:
        if in_:
            self.et, self.q = 0.0, True
        elif self.q:
            self.et += dt
            self.q = self.et < pt
        return self.q


class RTrig:
    """上升沿检测。"""

    def __init__(self) -> None:
        self.last = False

    def __call__(self, clk: bool) -> bool:
        q, self.last = clk and not self.last, clk
        return q


class CTU:
    """加计数器：上升沿计数，达到预置值后输出。"""

    def __init__(self, cv: int = 0) -> None:
        self.cv, self.q = cv, False
        self._edge = RTrig()

    def __call__(self, cu: bool, pv: int, reset: bool = False) -> bool:
        if reset:
            self.cv = 0
        elif self._edge(cu):
            self.cv += 1
        self.q = self.cv >= pv
        return self.q
