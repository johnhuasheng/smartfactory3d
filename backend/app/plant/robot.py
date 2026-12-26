"""六轴工业机器人：控制柜握手、轨迹规划（关节插补 + 直线插补）、夹爪。"""
from __future__ import annotations

import math

from . import layout as L
from .kinematics import HOME, fk, ik_down
from .material import Part

JOB_PICK, JOB_TOTE, JOB_REWORK, JOB_SCRAP, JOB_HOME = 1, 2, 3, 4, 5


def to_local(x: float, y: float, z: float) -> tuple[float, float, float]:
    """世界坐标 -> 机器人基座坐标（基座绕 y 轴旋转 180°）。"""
    return -(x - L.ROBOT_X), y, -(z - L.ROBOT_Z)


class Robot:
    def __init__(self) -> None:
        self.q = list(HOME)
        self.grip = 0.0               # 0 张开 1 夹紧
        self.held: Part | None = None
        self.busy = self.done = False
        self.servo_fault = False
        self.grip_fault = False       # 夹爪漏气，夹紧力不足
        self.job = 0
        self._path: list[tuple] = []
        self._seg: dict | None = None
        self._rate = 0.0              # 速度倍率斜坡，用于平滑暂停/恢复
        self.speed_deg = 0.0
        self.pick_cb = lambda: None
        self.place_cb = lambda job, slot, part: None

    # ---- 任务装载 ----
    def _load(self, job: int, slot: int, stack: dict) -> None:
        p: list[tuple] = []
        if job == JOB_PICK:
            tgt = (L.PICK_X, L.BELT_Y + L.PART_H / 2, L.LINE_Z)
            p = [("J", (tgt[0], L.HOVER_Y, tgt[2])), ("G", 0.0), ("L", tgt), ("G", 1.0), ("PICK",),
                 ("L", (tgt[0], L.HOVER_Y, tgt[2]))]
        elif job in (JOB_TOTE, JOB_REWORK, JOB_SCRAP):
            if job == JOB_TOTE:
                sx, sz = L.TOTE_SLOTS[slot % 4]
                tgt = (L.TOTE_LOAD_X + sx, L.TOTE_Y + L.TOTE_FLOOR + L.PART_H / 2, L.TOTE_Z + sz)
            else:
                n = stack[job]
                bx = L.REWORK_X if job == JOB_REWORK else L.SCRAP_X
                ox, oz = [(-.15, -.15), (.15, -.15), (-.15, .15), (.15, .15)][n % 4]
                tgt = (bx + ox, L.NG_BOX_Y + L.PART_H * (n // 4 + 0.5) + 0.01, L.NG_Z + oz)
            hover = (tgt[0], L.HOVER_Y, tgt[2])
            p = [("J", hover), ("L", tgt), ("PLACE", job, slot), ("G", 0.0), ("L", hover)]
        elif job == JOB_HOME:
            p = [("H",)]
        self._path, self._seg = p, None

    def _start_seg(self, s: tuple) -> dict:
        kind = s[0]
        if kind in ("J", "H"):
            goal = list(HOME) if kind == "H" else ik_down(*to_local(*s[1]))
            goal[5] = min((goal[5] + k * 180 for k in (-2, -1, 0, 1, 2)), key=lambda v: abs(v - self.q[5]) + 0.2 * abs(v))
            # 五次多项式峰值速度为平均速度的 1.875 倍
            dur = max(0.15, max(1.875 * abs(g - c) / v for g, c, v in zip(goal, self.q, L.ROBOT_VMAX)))
            return dict(k="J", a=list(self.q), b=goal, d=dur, t=0.0)
        if kind == "L":
            a = fk(self.q)
            b = to_local(*s[1])
            yaw = math.radians(self.q[0] - self.q[5])
            return dict(k="L", a=a, b=b, d=max(0.15, 1.875 * math.dist(a, b) / 1.5), t=0.0, yaw=yaw)
        if kind == "G":
            return dict(k="G", a=self.grip, b=s[1], d=0.22, t=0.0)
        return dict(k=kind, d=0.0, t=0.0, arg=s[1:])

    # ---- 周期执行 ----
    def step(self, dt: float, q: dict, qw: dict, stack: dict) -> None:
        en = q["ROB_ENABLE"] and not self.servo_fault
        if not q["ROB_START"]:
            self.done = False
        if q["ROB_START"] and en and not self.busy and not self.done:
            self.job = qw["ROB_JOB"]
            self._load(self.job, qw["ROB_SLOT"], stack)
            self.busy = True
        prev = list(self.q)
        if self.busy:
            self._rate += max(-dt / 0.15, min(dt / 0.25, (1.0 if en else 0.0) - self._rate))
            self._advance(dt * self._rate * max(0.05, qw["ROB_SPEED"] / 100))
        elif en and qw["ROB_JOG_AXIS"]:
            i = abs(qw["ROB_JOG_AXIS"]) - 1
            if 0 <= i < 6:
                lo, hi = L.ROBOT_LIMITS[i]
                step = math.copysign(18.0 * dt, qw["ROB_JOG_AXIS"])
                self.q[i] = max(lo, min(hi, self.q[i] + step))
        self.speed_deg = max(abs(a - b) for a, b in zip(self.q, prev)) / dt

    def _advance(self, dt: float) -> None:
        while self.busy and dt >= 0:
            if self._seg is None:
                if not self._path:
                    self.busy, self.done, self._rate = False, True, 0.0
                    return
                self._seg = self._start_seg(self._path.pop(0))
            s = self._seg
            s["t"] += dt
            u = 1.0 if s["d"] == 0 else min(1.0, s["t"] / s["d"])
            e = u ** 3 * (10 - 15 * u + 6 * u * u)
            if s["k"] == "J":
                self.q = [a + (b - a) * e for a, b in zip(s["a"], s["b"])]
            elif s["k"] == "L":
                p = [a + (b - a) * e for a, b in zip(s["a"], s["b"])]
                self.q = ik_down(*p, yaw=s["yaw"])
            elif s["k"] == "G":
                self.grip = s["a"] + (s["b"] - s["a"]) * u
            elif s["k"] == "PICK":
                if not self.grip_fault:
                    self.held = self.pick_cb()
            elif s["k"] == "PLACE" and self.held:
                self.place_cb(s["arg"][0], s["arg"][1], self.held)
                self.held = None
            if u < 1:
                return
            dt = s["t"] - s["d"]
            self._seg = None

    @property
    def at_home(self) -> bool:
        return all(abs(a - b) < 0.5 for a, b in zip(self.q, HOME))

    @property
    def tcp(self) -> tuple[float, float, float]:
        x, y, z = fk(self.q)
        return L.ROBOT_X - x, y, L.ROBOT_Z - z

    def abort(self) -> None:
        self.busy = self.done = False
        self._path, self._seg, self.held, self._rate = [], None, None, 0.0
