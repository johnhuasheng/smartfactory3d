"""加工中心：切削力、刀具磨损、主轴温升与尺寸误差模型。"""
from __future__ import annotations

from .material import Part
from .motion import Cylinder

# 产品程序：标准切削时间(s)、主轴转速(rpm)、单位切削功率系数
PROGRAMS = {
    1: dict(name="法兰盘 FL-100", time=6.5, rpm=6000, kc=1.00),
    2: dict(name="阀体 VB-200", time=8.5, rpm=7200, kc=1.08),
    3: dict(name="轴承座 BH-300", time=7.5, rpm=5400, kc=1.04),
}
AMBIENT = 24.0


class MachiningCenter:
    def __init__(self) -> None:
        self.door = Cylinder(0.7)
        self.clamp = Cylinder(0.45)
        self.rpm = 0.0
        self.z = 0.0                  # 主轴头进给位置 0=上 1=切削
        self.temp = 31.0
        self.wear = 0.0               # 刀具磨损 0..1
        self.load = 0.0               # 主轴负载 %
        self.busy = self.done = self.tool_done = False
        self.tool_timer = 0.0
        self.progress = 0.0
        self.broken = False           # 刀具崩刃
        self.coolant_fault = False
        self._retracting = False
        self._load_sum = self._load_t = 0.0

    def step(self, dt: float, q: dict, qw: dict, part: Part | None, pressure: float) -> int:
        self.door.cmd, self.clamp.cmd = q["CNC_DOOR"], q["CNC_CLAMP"]
        air = self.door.step(dt, pressure) + self.clamp.step(dt, pressure)
        en = q["CNC_ENABLE"]
        prog = PROGRAMS.get(qw["CNC_PROGRAM"], PROGRAMS[1])

        if q["CNC_START"] and not self.busy and not self.done and en and self.door.extended and self.clamp.extended and part:
            self.busy, self.progress, self._retracting = True, 0.0, False
            self._load_sum = self._load_t = 0.0
        if not q["CNC_START"]:
            self.done = False

        cutting = False
        want_rpm = prog["rpm"] if self.busy and en and not self._retracting else 0.0
        self.rpm += max(-6500 * dt, min(6500 * dt, want_rpm - self.rpm))
        if self.busy and en:
            if self._retracting:
                self.z = max(0.0, self.z - dt / 0.5)
                if self.z == 0 and self.rpm < 50:
                    self.busy, self.done = False, True
            elif self.rpm > want_rpm * 0.95:
                if self.z < 1:
                    self.z = min(1.0, self.z + dt / 0.5)
                elif part:
                    cutting = True

        feed = max(0.1, qw["CNC_FEED"] / 100)
        if cutting and part:
            # 切削力：材料硬度、进给量与刀具磨损共同决定
            force = prog["kc"] * (part.hardness / 200) * feed ** 0.8 * (1 + 0.20 * self.wear)
            if self.broken:
                force *= 1.7
            self.load = 42 * force
            self._load_sum += force * dt
            self._load_t += dt
            self.wear = min(1.5, self.wear + 0.0020 * force ** 1.6 * dt)
            self.progress = min(1.0, self.progress + dt * feed / prog["time"])
            part.machined = self.progress
            if self.progress >= 1:
                part.deviation = self._deviation(qw["CNC_COMP"], prog["kc"])
                self._retracting = True
        else:
            self.load = max(0.0, self.load - 160 * dt) if self.rpm < 100 else max(6.0, self.load - 160 * dt)

        # 主轴热模型：一阶惯性环节，冷却失效时热阻增大
        cooling = q["CNC_COOLANT"] and not self.coolant_fault
        heat_gain = 0.72 if cooling else 3.4
        tau = 90 if not self.coolant_fault else 45
        self.temp += (AMBIENT + heat_gain * self.load - self.temp) * dt / tau

        # 自动换刀
        if q["CNC_TOOL"] and en and not self.busy and not self.tool_done:
            self.tool_timer += dt
            if self.tool_timer >= 4.0:
                self.wear, self.tool_done, self.tool_timer = 0.0, True, 0.0
        if not q["CNC_TOOL"]:
            self.tool_done, self.tool_timer = False, 0.0
        self.cutting = cutting
        return air

    def _deviation(self, comp_um: float, kc: float) -> float:
        """最终尺寸偏差(µm)：让刀变形 + 刀具磨损 − 主轴热伸长 + 刀补。"""
        force = self._load_sum / max(self._load_t, 1e-6)
        deflection = 95.0 * (force / kc - 1.08)       # 程序已按标准工况(1.08)预补偿让刀量
        wear = 12.0 * self.wear
        thermal = 1.7 * (self.temp - 38.0)
        chip = 85.0 if self.broken else 0.0
        return deflection + wear - thermal + chip + comp_um
