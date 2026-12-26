"""基础运动部件：伺服轴、气缸、变频电机。"""
from __future__ import annotations

import math


class Axis:
    """梯形速度曲线定位轴。"""

    def __init__(self, vmax: float, acc: float, pos: float = 0.0):
        self.vmax, self.acc = vmax, acc
        self.pos = self.target = pos
        self.vel = 0.0

    @property
    def settled(self) -> bool:
        return self.pos == self.target and self.vel == 0.0

    def step(self, dt: float, enabled: bool = True) -> None:
        if enabled and self.settled:
            return
        if enabled:
            d = self.target - self.pos
            want = math.copysign(min(self.vmax, math.sqrt(2 * self.acc * abs(d))), d)
            rate = self.acc
        else:
            want, rate = 0.0, self.acc * 2.5
        dv = want - self.vel
        self.vel += max(-rate * dt, min(rate * dt, dv))
        old = self.target - self.pos
        self.pos += self.vel * dt
        new = self.target - self.pos
        if enabled and (old * new <= 0 or abs(new) < 5e-4) and abs(self.vel) < self.acc * dt * 4 + 0.05:
            self.pos, self.vel = self.target, 0.0


class Cylinder:
    """双作用气缸，速度随气源压力变化；断开指令后保持原位（双电控阀）。"""

    def __init__(self, stroke_time: float):
        self.stroke_time = stroke_time
        self.pos = 0.0
        self.cmd = False
        self.stuck = False

    def step(self, dt: float, pressure: float) -> bool:
        """返回本周期是否在动作（用于计算耗气量）。"""
        goal = 1.0 if self.cmd else 0.0
        if self.stuck or self.pos == goal or pressure < 150:
            return False
        d = dt / self.stroke_time * min(1.0, pressure / 520)
        self.pos = min(goal, self.pos + d) if goal > self.pos else max(goal, self.pos - d)
        return True

    @property
    def extended(self) -> bool:
        return self.pos >= 0.985

    @property
    def retracted(self) -> bool:
        return self.pos <= 0.015


class BeltMotor:
    """变频驱动皮带电机，含加减速与热过载保护。"""
    ACC = 0.9

    def __init__(self) -> None:
        self.speed = 0.0
        self.travel = 0.0
        self.jammed = False       # 注入故障：机械卡滞
        self.heat = 0.0           # 热继电器积累量，>=1 跳闸
        self.tripped = False
        self.running_hours = 0.0

    def step(self, dt: float, run: bool, setpoint: float) -> None:
        want = setpoint if run and not self.tripped else 0.0
        if self.jammed:
            if run and not self.tripped:
                self.heat += dt / 1.2     # 堵转电流使热继电器快速积累
                if self.heat >= 1:
                    self.tripped = True
            want = 0.0
        else:
            self.heat = max(0.0, self.heat - dt / 6)
            if self.heat == 0:
                self.tripped = False
        dv = want - self.speed
        lim = self.ACC * dt * (4 if self.jammed else 1)
        self.speed += max(-lim, min(lim, dv))
        self.travel += self.speed * dt
        if self.speed > 0.01:
            self.running_hours += dt / 3600

    @property
    def running(self) -> bool:
        return self.speed > 0.03

    @property
    def current(self) -> float:
        """电机电流（A），由负载工况推算。"""
        if self.jammed and not self.tripped and self.heat > 0:
            return 6.8
        return 0.0 if self.speed < 0.01 else 0.9 + 2.4 * self.speed
