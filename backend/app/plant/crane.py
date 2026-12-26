"""巷道堆垛机：三轴（行走 x、升降 y、货叉 z）伺服定位与存取作业。"""
from __future__ import annotations

from . import layout as L
from .material import Tote
from .motion import Axis

TASK_STORE, TASK_RETRIEVE, TASK_HOME, TASK_GOTO = 1, 2, 3, 4
LIFT = 0.10


class Crane:
    def __init__(self) -> None:
        self.x = Axis(2.2, 0.9, L.RACK_X0)
        self.y = Axis(0.9, 0.7, L.RACK_Y0)
        self.f = Axis(0.95, 1.2, 0.0)       # 货叉：+ 朝向料箱线，- 朝向货架
        self.tote: Tote | None = None
        self.busy = self.done = False
        self.fault = False                  # 变频器/定位故障
        self._path: list[tuple] = []
        self.take = lambda src: None
        self.give = lambda dst, tote: None

    def _load(self, task: int, col: int, lvl: int) -> None:
        rx, ry = L.rack_pos(max(1, col), max(1, lvl))
        ty = L.TOTE_Y
        get = lambda x, y, side, src: [("M", x, y - LIFT / 2), ("F", side), ("M", x, y), ("TAKE", src),
                                       ("M", x, y + LIFT / 2), ("F", 0.0)]
        put = lambda x, y, side, dst: [("M", x, y + LIFT / 2), ("F", side), ("M", x, y), ("GIVE", dst),
                                       ("M", x, y - LIFT / 2), ("F", 0.0)]
        rack = ("RACK", col, lvl)
        self._path = {
            TASK_STORE: get(L.TOTE_IN_X, ty, 1.0, ("IN",)) + put(rx, ry, -1.0, rack),
            TASK_RETRIEVE: get(rx, ry, -1.0, rack) + put(L.OUT_X, ty, 1.0, ("OUT",)),
            TASK_HOME: [("F", 0.0), ("M", L.RACK_X0, L.RACK_Y0)],
            TASK_GOTO: [("F", 0.0), ("M", rx, ry)],
        }.get(task, [])

    def step(self, dt: float, q: dict, qw: dict) -> None:
        en = q["CRANE_ENABLE"] and not self.fault
        if not q["CRANE_START"]:
            self.done = False
        if q["CRANE_START"] and en and not self.busy and not self.done:
            self._load(qw["CRANE_TASK"], qw["CRANE_COL"], qw["CRANE_LEVEL"])
            self.busy = True
        if self.busy and en and self.x.settled and self.y.settled and self.f.settled:
            if not self._path:
                self.busy, self.done = False, True
            else:
                s = self._path.pop(0)
                if s[0] == "M":
                    self.x.target, self.y.target = s[1], s[2]
                elif s[0] == "F":
                    self.f.target = s[1] * L.CRANE_FORK
                elif s[0] == "TAKE":
                    self.tote = self.take(s[1])
                elif self.tote:
                    self.give(s[1], self.tote)
                    self.tote = None
        for a in (self.x, self.y, self.f):
            a.step(dt, en)
        if self.tote:
            self.tote.x, self.tote.y, self.tote.z = self.x.pos, self.y.pos, L.AISLE_Z + self.f.pos

    @property
    def at_home(self) -> bool:
        return abs(self.x.pos - L.RACK_X0) < 0.02 and abs(self.y.pos - L.RACK_Y0) < 0.08 and abs(self.f.pos) < 0.01

    def abort(self) -> None:
        self.busy = self.done = False
        self._path, self.tote = [], None
        for a in (self.x, self.y, self.f):
            a.target = a.pos
            a.vel = 0.0
