"""工站顺控基类（SFC）：每个工站是一个独立状态机，由主程序在扫描周期中调用。"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..program import Program


class Station:
    name = ""
    title = ""
    steps: dict[int, str] = {}
    safe_steps: set[int] = {0}      # 允许停机的步

    def __init__(self, prog: "Program") -> None:
        self.p = prog
        self.step = 0
        self.t = 0.0
        self.busy_time = 0.0
        self.limit = 0.0                 # 当前步的监视时间，0 表示不监视

    def goto(self, step: int) -> None:
        self.step, self.t, self.limit = step, 0.0, 0.0

    def scan(self, dt: float) -> None:
        self.t += dt
        if self.step not in self.safe_steps:
            self.busy_time += dt
        self.logic()

    def logic(self) -> None:
        raise NotImplementedError

    def timeout(self, limit: float, code: str) -> bool:
        """步超时监视：超时则触发故障。"""
        self.limit = limit
        if self.t > limit:
            self.p.trip(code)
            return True
        return False

    def conditions(self) -> list[tuple[str, bool]]:
        """当前等待步的转移条件（说明, 是否满足），全部满足才进入下一步。控制逻辑与监视画面共用。"""
        return []

    def permitted(self) -> bool:
        return all(ok for _, ok in self.conditions())

    def reset(self) -> None:
        self.goto(0)

    @property
    def safe(self) -> bool:
        return self.step in self.safe_steps

    def status(self) -> dict:
        return dict(name=self.name, title=self.title, step=self.step, text=self.steps[self.step], t=round(self.t, 1),
                    limit=round(self.limit, 1), conds=[[a, int(bool(b))] for a, b in self.conditions()])
