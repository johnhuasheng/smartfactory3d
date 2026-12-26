"""虚拟工厂：接收 PLC 输出，推进全部设备与物料的物理状态，产生传感器输入。

PLC 程序不直接访问本模块内的任何状态，只能通过 I/O 映像交互，
因此把驱动换成 Modbus/OPC UA 后，PLC 程序无需修改。
"""
from __future__ import annotations

from . import layout as L
from .crane import Crane
from .machine import MachiningCenter
from .material import Part, Tote, blank_hardness
from .motion import BeltMotor, Cylinder
from .robot import JOB_REWORK, JOB_SCRAP, JOB_TOTE, Robot

FAULTS = {
    "belt_jam": ("cv2", "加工输送机卡滞", "皮带堵转，热继电器过载跳闸"),
    "s3_dead": ("cnc", "加工位光电失效", "传感器无信号，工件到位检测超时"),
    "clamp_stuck": ("cnc", "夹具气缸卡死", "夹紧/松开动作无法到位"),
    "tool_broken": ("cnc", "刀具崩刃", "切削力上升，尺寸连续超差"),
    "coolant": ("cnc", "冷却系统失效", "主轴温度持续升高，尺寸漂移"),
    "camera": ("vision", "视觉相机通讯中断", "触发后无测量结果返回"),
    "grip_leak": ("robot", "机器人夹爪漏气", "抓取后有料检测失败"),
    "servo": ("robot", "机器人伺服报警", "伺服就绪信号丢失"),
    "door": ("robot", "机器人安全门打开", "安全回路断开，机器人立即停止"),
    "crane": ("crane", "堆垛机变频器故障", "就绪信号丢失，作业中断"),
    "air_leak": ("plc", "气源管路泄漏", "系统压力持续下降"),
}


class Plant:
    def __init__(self) -> None:
        self.t = 0.0
        self.faults: set[str] = set()
        self.estop_pressed = False
        self.belts = {n: BeltMotor() for n in L.CONVEYORS}
        self.tc = {"TC1": BeltMotor(), "TC2": BeltMotor(), "OC": BeltMotor()}
        self.feeder = Cylinder(0.55)
        self.stops = {n: Cylinder(0.15) for n in ("ST1", "ST2", "ST3", "ST4")}
        self.cnc = MachiningCenter()
        self.robot = Robot()
        self.crane = Crane()
        self.robot.pick_cb, self.robot.place_cb = self._pick, self._place
        self.crane.take, self.crane.give = self._take_tote, self._give_tote

        self.line: list[Part] = []          # 主线上的工件，按 x 从大到小
        self.pushing: Part | None = None    # 推料机构前的工件
        self.totes: list[Tote] = []         # 料箱线上的料箱
        self.outbound: list[Tote] = []
        self.rack: dict[tuple[int, int], Tote] = {}
        self.boxes = {JOB_REWORK: [], JOB_SCRAP: []}
        self.magazine = 48
        self.tote_stock = 10
        self.blank_no = 0
        self.blank_type = 1                 # 料仓内坯料型号，随加工程序切换
        self.part_no = 0
        self.tote_no = 0
        self.shipped_totes = 0
        self.pressure = 600.0
        self.compressor = False
        self.cam = dict(timer=0.0, busy=False, done=False, value=0)
        self.tote_disp = dict(timer=0.0, done=False)
        self.out_timer = 0.0
        self.power = 0.0
        self.energy = 0.0

    # ---------------- 物料交接 ----------------
    def _part_at(self, x: float, tol: float = 0.03) -> Part | None:
        return next((p for p in self.line if abs(p.x - x) <= tol), None)

    def _pick(self) -> Part | None:
        p = self._part_at(L.PICK_X)
        if p:
            self.line.remove(p)
        return p

    def _place(self, job: int, slot: int, part: Part) -> None:
        if job == JOB_TOTE:
            t = next((t for t in self.totes if abs(t.x - L.TOTE_LOAD_X) < 0.05), None)
            if t:
                t.parts[slot % 4] = part
        else:
            self.boxes[job].append(part)

    def _take_tote(self, src: tuple) -> Tote | None:
        if src[0] == "IN":
            t = next((t for t in self.totes if abs(t.x - L.TOTE_IN_X) < 0.05), None)
            if t:
                self.totes.remove(t)
            return t
        return self.rack.pop((src[1], src[2]), None)

    def _give_tote(self, dst: tuple, tote: Tote) -> None:
        if dst[0] == "RACK":
            self.rack[(dst[1], dst[2])] = tote
        else:
            tote.x, tote.y, tote.z = L.OUT_X, L.TOTE_Y, L.OUT_Z0
            self.outbound.append(tote)

    # ---------------- 现场人工操作 ----------------
    def refill_blanks(self) -> int:
        n = L.MAGAZINE_MAX - self.magazine
        self.magazine = L.MAGAZINE_MAX
        return n

    def refill_totes(self) -> int:
        n = L.TOTE_STACK_MAX - self.tote_stock
        self.tote_stock = L.TOTE_STACK_MAX
        return n

    def empty_box(self, job: int) -> int:
        n = len(self.boxes[job])
        self.boxes[job].clear()
        return n

    def clear_line(self) -> dict:
        """人工清线：移走产线上全部在制品与料箱，设备回到初始可动状态。"""
        info = dict(parts=len(self.line) + (self.robot.held is not None) + (self.pushing is not None),
                    totes=len(self.totes) + (self.crane.tote is not None))
        self.line.clear()
        self.totes.clear()
        self.pushing = None
        self.robot.abort()
        self.robot.grip = 0.0
        self.crane.abort()
        c = self.cnc
        c.busy = c.done = False
        c.z = c.progress = 0.0
        self.cam.update(timer=0.0, busy=False, done=False)
        return info

    # ---------------- 物理推进 ----------------
    def step(self, dt: float, q: dict, qw: dict) -> None:
        self.t += dt
        self.blank_type = qw["CNC_PROGRAM"] or 1
        f = self.faults
        self.belts["CV2"].jammed = "belt_jam" in f
        self.cnc.clamp.stuck = "clamp_stuck" in f
        self.cnc.broken = "tool_broken" in f
        self.cnc.coolant_fault = "coolant" in f
        self.robot.grip_fault = "grip_leak" in f
        self.robot.servo_fault = "servo" in f or "door" in f
        self.crane.fault = "crane" in f

        pwr = q["DRIVE_PWR"] and not self.estop_pressed     # 急停直接切断驱动主电源
        if not pwr:
            q = {**q, "CNC_ENABLE": False, "ROB_ENABLE": False, "CRANE_ENABLE": False,
                 "CV1": False, "CV2": False, "CV3": False, "CV4": False, "TC1": False, "TC2": False, "OC": False}

        v = qw["CV_SPEED"] / 1000
        for n, m in self.belts.items():
            m.step(dt, q[n], v)
        for n, m in self.tc.items():
            m.step(dt, q[n], 0.45)

        # 气动系统
        air = 0
        self.feeder.cmd = q["FEED_PUSH"]
        air += self._step_feeder(dt, qw["CNC_PROGRAM"])
        for n, c in self.stops.items():
            c.cmd = q[n]
            air += c.step(dt, self.pressure)
        air += self.cnc.step(dt, q, qw, self._part_at(L.CNC_X), self.pressure)
        self._step_air(dt, air)

        self._step_line(dt)
        self._step_totes(dt)
        self._step_camera(dt, q)
        self.robot.step(dt, q, qw, {k: len(b) for k, b in self.boxes.items()})
        self.crane.step(dt, q, qw)
        self._step_power(dt, q)

    def _step_feeder(self, dt: float, product: int) -> bool:
        c = self.feeder
        if c.cmd and c.retracted and self.pushing is None and self.magazine > 0 and self.pressure >= 150:
            self.magazine -= 1
            self.part_no += 1
            self.pushing = Part(self.part_no, product or 1, blank_hardness(self.blank_no), L.FEED_X, L.BELT_Y, -0.72)
            self.blank_no += 1
        moving = c.step(dt, self.pressure)
        if self.pushing:
            self.pushing.z = max(self.pushing.z, -0.72 * (1 - c.pos))
            if c.extended:
                self.pushing.z = 0.0
                self.line.append(self.pushing)
                self.line.sort(key=lambda p: -p.x)
                self.pushing = None
        return moving

    def _step_air(self, dt: float, moving: int) -> None:
        if self.pressure < 560:
            self.compressor = True
        elif self.pressure > 640:
            self.compressor = False
        self.pressure += dt * ((9.0 if self.compressor else 0.0) - 6.5 * moving - 0.4)
        if "air_leak" in self.faults:
            self.pressure -= dt * 32 * self.pressure / 600
        self.pressure = max(0.0, self.pressure)

    def _step_line(self, dt: float) -> None:
        pitch = L.PART_W + L.PART_GAP
        stops = [(L.ST1_X, "ST1"), (L.CNC_X, "ST2"), (L.VIS_X, "ST3")]
        clamped = self.cnc.clamp.pos > 0.2
        ahead = None
        for p in self.line:
            belt = next((self.belts[n] for n, (a, b) in L.CONVEYORS.items() if a <= p.x < b), None)
            nx = p.x + (belt.speed * dt if belt else 0.0)
            for sx, name in stops:
                if self.stops[name].pos < 0.5 and p.x <= sx + 1e-6 < nx:
                    nx = sx
            if clamped and abs(p.x - L.CNC_X) < 0.03:
                nx = p.x
            nx = min(nx, L.PICK_X)
            if ahead is not None:
                nx = min(nx, max(p.x, ahead - pitch))
            p.x, p.y, p.z = nx, L.BELT_Y, 0.0
            ahead = nx

    def _step_totes(self, dt: float) -> None:
        self.totes.sort(key=lambda t: -t.x)
        ahead = None
        for t in self.totes:
            m = self.tc["TC1"] if t.x < L.TC["TC1"][1] else self.tc["TC2"]
            nx = t.x + m.speed * dt
            if self.stops["ST4"].pos < 0.5 and t.x <= L.TOTE_LOAD_X + 1e-6 < nx:
                nx = L.TOTE_LOAD_X
            nx = min(nx, L.TOTE_IN_X)
            if ahead is not None:
                nx = min(nx, max(t.x, ahead - L.TOTE_L - 0.06))
            t.x, ahead = nx, nx
        ahead = None
        for t in self.outbound:
            nz = min(t.z + self.tc["OC"].speed * dt, L.OUT_Z1)
            if ahead is not None:
                nz = min(nz, max(t.z, ahead - L.TOTE_L - 0.06))
            t.z, ahead = nz, nz
        if self.outbound and self.outbound[0].z >= L.OUT_Z1 - 1e-3:
            self.out_timer += dt
            if self.out_timer > 4.0:        # 叉车取走
                self.outbound.pop(0)
                self.shipped_totes += 1
                self.out_timer = 0.0

    def step_dispenser(self, dt: float, cmd: bool) -> None:
        d = self.tote_disp
        if not cmd:
            d.update(timer=0.0, done=False)
        elif not d["done"] and self.tote_stock > 0:
            if all(abs(t.x - L.TOTE_FEED_X) > L.TOTE_L for t in self.totes):
                d["timer"] += dt
                if d["timer"] >= 1.2:
                    self.tote_stock -= 1
                    self.tote_no += 1
                    self.totes.append(Tote(self.tote_no, L.TOTE_FEED_X, L.TOTE_Y, L.TOTE_Z))
                    d["done"] = True

    def _step_camera(self, dt: float, q: dict) -> None:
        self.step_dispenser(dt, q["TOTE_DISP"])
        c = self.cam
        if not q["CAM_TRIG"]:
            c.update(timer=0.0, busy=False, done=False)
        elif not c["done"] and "camera" not in self.faults:
            c["busy"] = True
            c["timer"] += dt
            if c["timer"] >= 0.8:
                p = self._part_at(L.VIS_X)
                # 相机分辨率 0.5 µm；未加工工件按余量 +999 µm 输出
                dev = p.deviation if p and p.deviation is not None else 999.0
                c.update(value=round(dev * 2) * 5, busy=False, done=True)

    def _step_power(self, dt: float, q: dict) -> None:
        kw = 0.35 + (0.4 if q["CAM_LIGHT"] else 0) + (2.2 if self.compressor else 0)
        kw += sum(0.12 + 0.7 * m.speed for m in (*self.belts.values(), *self.tc.values()) if m.speed > 0.01)
        kw += self.cnc.rpm / 6000 * 0.9 + self.cnc.load / 100 * 7.5 + (0.55 if q["CNC_COOLANT"] else 0)
        kw += (0.3 if q["ROB_ENABLE"] else 0) + self.robot.speed_deg / 120 * 1.6
        kw += abs(self.crane.x.vel) * 1.1 + max(0.0, self.crane.y.vel) * 3.0
        self.power += (kw - self.power) * min(1.0, dt / 0.3)
        self.energy += self.power * dt / 3600

    # ---------------- 传感器采集 ----------------
    def read(self, i: dict, iw: dict) -> None:
        f = self.faults
        half = L.PART_W / 2
        i["ESTOP_OK"] = not self.estop_pressed
        i["DOOR_OK"] = "door" not in f
        i["AIR_OK"] = self.pressure > 420
        i["FEED_EXT"], i["FEED_RET"] = self.feeder.extended, self.feeder.retracted
        i["MAG_PRESENT"], i["MAG_LOW"] = self.magazine > 0, self.magazine <= 8
        for name, sx in L.SENSORS.items():
            if name in ("S3_CNC", "S5_VISION", "S6_PICK"):       # 定位型传感器，窄检测窗口
                i[name] = any(abs(p.x - sx) < 0.012 for p in self.line)
            else:
                i[name] = any(abs(p.x - sx) < half for p in self.line)
        if "s3_dead" in f:
            i["S3_CNC"] = False
        for n, m in self.belts.items():
            i[f"{n}_RUN"], i[f"{n}_OL_OK"] = m.running, not m.tripped
            iw[f"{n}_AMP"] = round(m.current * 100)
        c = self.cnc
        i["CNC_CLOSED"], i["CNC_OPEN"] = c.door.extended, c.door.retracted
        i["CNC_CLAMPED"], i["CNC_UNCLAMPED"] = c.clamp.extended, c.clamp.retracted
        i["CNC_BUSY"], i["CNC_DONE"], i["CNC_TOOL_DONE"] = c.busy, c.done, c.tool_done
        i["CAM_READY"], i["CAM_DONE"] = "camera" not in f, self.cam["done"]
        r = self.robot
        i["ROB_READY"], i["ROB_BUSY"], i["ROB_DONE"] = not r.servo_fault, r.busy, r.done
        i["ROB_HOME"], i["ROB_GRIPPED"] = r.at_home, r.held is not None
        i["BOX_RW_FULL"] = len(self.boxes[JOB_REWORK]) >= L.NG_CAPACITY
        i["BOX_SC_FULL"] = len(self.boxes[JOB_SCRAP]) >= L.NG_CAPACITY
        i["TOTE_DISP_DONE"], i["TOTE_STOCK"] = self.tote_disp["done"], self.tote_stock > 0
        i["S7_TOTE_LOAD"] = any(abs(t.x - L.TOTE_LOAD_X) < 0.012 for t in self.totes)
        i["S8_TOTE_IN"] = any(abs(t.x - L.TOTE_IN_X) < 0.012 for t in self.totes)
        i["TC1_RUN"], i["TC2_RUN"] = self.tc["TC1"].running, self.tc["TC2"].running
        k = self.crane
        i["CRANE_READY"], i["CRANE_BUSY"], i["CRANE_DONE"] = not k.fault, k.busy, k.done
        i["CRANE_HOME"], i["CRANE_LOADED"] = k.at_home, k.tote is not None
        i["S9_OUT"] = any(t.z < L.OUT_Z0 + L.TOTE_L + 0.1 for t in self.outbound)

        iw["AIR_KPA"], iw["CNC_RPM"] = round(self.pressure), round(c.rpm)
        iw["CNC_LOAD"], iw["CNC_TEMP"] = round(c.load * 10), round(c.temp * 10)
        iw["CAM_DEV"], iw["MAG_COUNT"], iw["TOTE_COUNT"] = self.cam["value"], self.magazine, self.tote_stock
        for n in range(6):
            iw[f"ROB_J{n + 1}"] = round(r.q[n] * 10)
        iw["CRANE_X"], iw["CRANE_Y"], iw["CRANE_F"] = round(k.x.pos * 1000), round(k.y.pos * 1000), round(k.f.pos * 1000)
        iw["POWER_KW"] = round(self.power * 100)

    # ---------------- 三维场景快照 ----------------
    def frame(self) -> dict:
        r3 = lambda v: round(v, 3)
        parts = [[p.id, p.product, r3(p.x), r3(p.y), r3(p.z), r3(p.machined)] for p in self.line]
        if self.pushing:
            p = self.pushing
            parts.append([p.id, p.product, r3(p.x), p.y, r3(p.z), 0])
        tote = lambda t, y: [t.id, r3(t.x), r3(y), r3(t.z), [p.product if p else 0 for p in t.parts]]
        totes = [tote(t, L.TOTE_Y) for t in self.totes + self.outbound]
        if self.crane.tote:
            totes.append(tote(self.crane.tote, self.crane.tote.y))
        c, r = self.cnc, self.robot
        return {
            "parts": parts, "totes": totes,
            "held": [r.held.id, r.held.product] if r.held else None,
            "robot": [round(a, 2) for a in r.q], "grip": r3(r.grip),
            "crane": [r3(self.crane.x.pos), r3(self.crane.y.pos), r3(self.crane.f.pos)],
            "belts": {n: r3(m.travel % 1000) for n, m in (*self.belts.items(), *self.tc.items())},
            "stops": {n: r3(s.pos) for n, s in self.stops.items()},
            "feeder": r3(self.feeder.pos), "mag": self.magazine, "blank": self.blank_type, "stock": self.tote_stock,
            "disp": r3(min(1, self.tote_disp["timer"] / 1.2)) if not self.tote_disp["done"] else 0,
            "cnc": {"door": r3(c.door.pos), "clamp": r3(c.clamp.pos), "z": r3(c.z), "rpm": round(c.rpm),
                    "cut": getattr(c, "cutting", False), "p": r3(c.progress)},
            "cam": self.cam["busy"],
            "boxes": [[p.product for p in self.boxes[JOB_REWORK]], [p.product for p in self.boxes[JOB_SCRAP]]],
            "door": "door" not in self.faults,
            "rack": [[c, l, next((p.product for p in t.parts if p), 0), t.count] for (c, l), t in self.rack.items()],
        }
