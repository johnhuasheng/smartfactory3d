"""PLC 主程序：运行模式管理、安全联锁、故障处理、工站调度与输出合成。

每个扫描周期由运行时调用一次 scan()：读输入映像 -> 执行逻辑 -> 写输出映像。
程序只读写 I/O 映像，不接触虚拟设备内部状态。
"""
from __future__ import annotations

from collections import deque
from typing import Callable

from . import io_map, params
from .alarms import DEFS as ALARM_DEFS, AlarmManager
from .blocks import TON, RTrig
from .manual import ManualControl
from .stations.cnc import Cnc
from .stations.crane import CraneStation
from .stations.feeder import Feeder
from .stations.robot import RobotStation
from .stations.tote import ToteLine
from .stations.vision import Vision

STOPPED, RESETTING, IDLE, RUN, STOPPING, FAULT, ESTOP = "stopped", "resetting", "idle", "run", "stopping", "fault", "estop"
STATE_TEXT = {STOPPED: "已停止", RESETTING: "复位中", IDLE: "就绪", RUN: "自动运行", STOPPING: "停止中",
              FAULT: "故障停机", ESTOP: "急停"}
AUTO, MANUAL = "auto", "manual"
WARM_TEMP, WARM_GAIN = 38.0, 1.7     # 主轴热平衡温度（℃）与热伸长系数（µm/℃），用于冷机补偿
WEAR_BASE, WEAR_GAIN, WEAR_MAX = 15, 0.5, 30     # 磨损补偿：零补偿件数、每件磨损量（µm）、补偿上限（µm）
MOTORS = ("CV1", "CV2", "CV3", "CV4")

Result = tuple[bool, str]


class Program:
    def __init__(self, par: dict | None = None) -> None:
        self.par = par or params.defaults()
        self.I, self.IW = io_map.zero_inputs()
        self.O, self.W = io_map.zero_outputs()      # 自动程序的保持型输出
        self.Q, self.QW = io_map.zero_outputs()     # 最终输出映像
        self.state, self.mode = STOPPED, AUTO
        self.homed = False
        self.track_lost = False                     # 手动移动过物料，跟踪数据失效
        self.now = 0.0
        self.run_clock = 0.0
        self.scan_count = 0
        self.soft_estop = False
        self.alarms = AlarmManager()
        self.manual = ManualControl(self)
        self.events: list[tuple] = []               # 供 MES/记录服务消费

        self.feeder, self.cnc, self.vision = Feeder(self), Cnc(self), Vision(self)
        self.robot, self.tote, self.crane = RobotStation(self), ToteLine(self), CraneStation(self)
        self.stations = [self.feeder, self.cnc, self.vision, self.robot, self.tote, self.crane]
        self.infeed: deque[dict] = deque()          # 上料段物料跟踪队列
        self.sn = 0
        self.order: dict | None = None              # 当前订单数据块（由 MES 层写入）
        self.finished_orders: set[int] = set()

        self._home_step = {"robot": 0, "crane": 0}
        self._home_out: dict = {}
        self._home_t = 0.0
        self._belt_fb = {n: TON() for n in MOTORS}
        self._blink = 0.0
        self._estop_edge = RTrig()

    # ---------------- 公共查询 ----------------
    @property
    def running(self) -> bool:
        return self.state == RUN

    @property
    def active(self) -> bool:
        return self.state in (RUN, STOPPING)

    @property
    def wip(self) -> int:
        return len(self.infeed) + sum(s.part is not None for s in (self.cnc, self.vision, self.robot))

    def log(self, text: str, kind: str = "event") -> None:
        self.events.append(("log", kind, text, self.now))

    def trip(self, code: str) -> None:
        """工站触发的锁存故障，条件本身瞬时成立，复位即可清除。"""
        self.alarms.set(code, True, self.now)
        self.alarms.active[code].cond = False

    def halt(self, code: str) -> None:
        """程序异常时的安全停机：锁存故障并切断全部输出。"""
        self.trip(code)
        self.state = FAULT
        self.homed = False
        self._home_out = {}
        for n in self.Q:
            self.Q[n] = False
        self.Q["LAMP_R"] = True

    # ---------------- 订单与物料跟踪 ----------------
    def order_needs_blank(self) -> bool:
        o = self.order
        return o is not None and not o["closing"] and o["released"] - o["rework"] - o["scrap"] < o["qty"]

    def order_finished(self, order_id: int | None) -> bool:
        return order_id in self.finished_orders

    def new_record(self) -> dict:
        self.sn += 1
        self.order["released"] += 1
        self.events.append(("order", self.order["id"]))
        return dict(sn=self.sn, order=self.order["id"], order_no=self.order["no"], product=self.order["product"], t_in=self.now)

    def on_inspected(self, part: dict) -> None:
        part["t_out"] = self.now
        o = self.order
        if o and o["id"] == part["order"] and part["result"] != "OK":
            o["rework" if part["result"] == "RW" else "scrap"] += 1
        self.events.append(("inspected", dict(part)))

    def on_sorted(self, part: dict) -> None:
        o = self.order
        if o and o["id"] == part["order"] and part["result"] == "OK":
            o["good"] += 1
            if o["good"] >= o["qty"]:
                self.finished_orders.add(o["id"])
        self.events.append(("sorted", dict(part)))

    def on_stored(self, slot: tuple, job: dict) -> None:
        self.events.append(("stored", slot, dict(job), self.now))

    def on_shipped(self, slot: tuple, job: dict) -> None:
        self.events.append(("shipped", slot, dict(job), self.now))

    # ---------------- 监视数据 ----------------
    def monitor(self) -> dict:
        """供“程序监视”画面显示：启动联锁、定时器与计数器的当前值和设定值。"""
        s, par = self.state, self.par
        start = [("自动模式", self.mode == AUTO), ("无急停、无故障", s not in (ESTOP, FAULT) and not self.alarms.has_fault), ("设备已回原点", self.homed),
                 ("物料跟踪有效", not self.track_lost), ("未在复位或停止过程中", s not in (RESETTING, STOPPING))]
        timers = [(f"{x.title}步超时", x.t if x.limit else 0.0, x.limit) for x in self.stations]      # 设定值 0：当前步不监视
        timers += [(f"{n} 运行反馈", t.et, 3.0) for n, t in self._belt_fb.items()]
        timers.append(("回原点超时", self._home_t if s == RESETTING else 0.0, 30.0 if s == RESETTING else 0.0))
        counters = [("刀具加工件数", self.cnc.tool_count, par["tool_life"]), ("连续不合格件数", self.vision.ng_run, par["ng_limit"]),
                    ("机器人抓取重试", self.robot.retry, par["grip_retry"]), ("当前料箱装入件数", len(self.tote.items), par["tote_qty"]),
                    ("上料段排队件数", len(self.infeed), par["queue_limit"])]
        if self.order:
            counters.append(("当前任务合格件数", self.order["good"], self.order["qty"]))
        return dict(start=[[a, int(b)] for a, b in start], timers=[[n, round(v, 2), round(pt, 1)] for n, v, pt in timers],
                    counters=[[n, v, int(pv)] for n, v, pv in counters])

    # ---------------- 操作指令 ----------------
    def cmd_start(self) -> Result:
        if self.mode != AUTO:
            return False, "手动模式下不能启动自动运行，请先切换到自动模式"
        if self.state == RUN:
            return False, "产线已在自动运行"
        if self.state in (ESTOP, FAULT):
            return False, "存在急停或故障，请先排除并复位"
        if self.state in (RESETTING, STOPPING):
            return False, f"当前{STATE_TEXT[self.state]}，请稍候"
        if not self.homed:
            return False, "设备未回原点，请先复位"
        if self.track_lost:
            return False, "手动操作后物料位置已改变，请先执行清线"
        self.state = RUN
        self.log("启动自动运行", "operate")
        return True, "自动运行已启动"

    def cmd_stop(self) -> Result:
        if self.state != RUN:
            return False, "产线未在运行"
        self.state = STOPPING
        self.log("停止：各工站完成当前动作后停机", "operate")
        return True, "正在停止，各工站将完成当前动作"

    def cmd_reset(self) -> Result:
        if self.active:
            return False, "运行中无需复位"
        if self.soft_estop or not self.I["ESTOP_OK"]:
            return False, "急停按钮未释放"
        remain = self.alarms.reset(self.now)
        if remain:
            return False, "故障条件仍存在：" + "、".join(ALARM_DEFS[c][2] for c in remain)
        if self.mode == MANUAL:
            self.state = IDLE
            self.log("故障复位（手动模式）", "operate")
            return True, "故障已复位"
        self.state = RESETTING
        self._home_step = {"robot": 0, "crane": 0}
        self._home_out, self._home_t = {}, 0.0
        self.log("复位：设备回原点", "operate")
        return True, "正在复位，设备回原点"

    def cmd_estop(self, pressed: bool) -> Result:
        self.soft_estop = pressed
        self.log("按下急停" if pressed else "释放急停按钮", "operate")
        return True, "急停已触发" if pressed else "急停按钮已释放，请复位"

    def cmd_mode(self, mode: str) -> Result:
        if mode not in (AUTO, MANUAL):
            return False, "未知模式"
        if mode == self.mode:
            return True, "模式未改变"
        if self.state not in (STOPPED, IDLE):
            return False, "请先停止产线并排除故障，再切换模式"
        if mode == MANUAL and not all(s.safe for s in self.stations):
            return False, "有工站动作未完成，请恢复运行后正常停止，或先执行清线"
        self.manual.release()
        self.mode, self.homed = mode, False
        self.state = STOPPED
        self.log("切换到" + ("自动模式" if mode == AUTO else "手动模式"), "operate")
        return True, "已切换到" + ("自动模式，启动前请复位" if mode == AUTO else "手动模式")

    def can_clear(self) -> Result:
        if self.active or self.state == RESETTING:
            return False, "请先停止产线再清线"
        if self.state == ESTOP:
            return False, "急停状态下不能清线，请先释放急停并复位"
        return True, ""

    def clear_tracking(self) -> dict:
        """清线后重置全部工站与跟踪数据，未入库的产品从订单中扣回。"""
        lost = list(self.tote.items)
        qty = len(lost) + (self.tote.inbound or {}).get("qty", 0)
        order_ids = [x["order"] for x in lost]
        if self.tote.inbound:
            order_ids += [self.tote.inbound["order"]] * self.tote.inbound["qty"]
        if self.crane.step == 1 and self.crane.job and self.crane.job is not self.tote.inbound:
            qty += self.crane.job["qty"]
            order_ids += [self.crane.job["order"]] * self.crane.job["qty"]
        gone = [x["sn"] for x in (self.vision.part, self.robot.part, *lost) if x and "result" in x]
        for job in (self.tote.inbound, self.crane.job if self.crane.step == 1 else None):
            gone += job["sns"] if job else []
        self.events.append(("cleared", sorted(set(gone)), self.now))
        o = self.order
        if o:
            back = sum(i == o["id"] for i in order_ids)
            o["good"] -= back
            if o["good"] < o["qty"]:
                self.finished_orders.discard(o["id"])
            # 已投料数恢复为“已完成合格 + 不合格”，在制品重新投料
            o["released"] = o["good"] + o["rework"] + o["scrap"]
            self.events.append(("order", o["id"]))
        if self.crane.step == 2:            # 出库途中被清走的料箱按人工出库处理
            self.crane.rack.pop(self.crane.slot, None)
            self.on_shipped(self.crane.slot, self.crane.job)
        for s in self.stations:
            s.reset()
        self.infeed.clear()
        for n in self.O:
            self.O[n] = False
        self.track_lost = self.homed = False
        if self.state == IDLE:
            self.state = STOPPED
        return dict(good=qty)

    # ---------------- 扫描周期 ----------------
    def scan(self, dt: float) -> None:
        self.scan_count += 1
        self.now += dt
        self._blink = (self._blink + dt) % 1.0
        self._safety(dt)
        if self.state == RESETTING:
            self._homing(dt)
        if self.active:
            if self.state == RUN:
                self.run_clock += dt
            for s in self.stations:
                s.scan(dt)
                if not self.active or self.alarms.has_fault:
                    break
            if self.state == STOPPING and all(s.safe for s in self.stations):
                self.state = STOPPED
                self.log("产线已停止")
        if self.mode == MANUAL:
            self.manual.scan(dt)
        if self.alarms.has_fault and self.state not in (FAULT, ESTOP):
            self.state = FAULT
            self.manual.release()
        self._outputs()

    def _safety(self, dt: float) -> None:
        i, iw, now, al = self.I, self.IW, self.now, self.alarms
        estop = self.soft_estop or not i["ESTOP_OK"]
        al.set("E001", estop, now)
        if self._estop_edge(estop):
            self.state = ESTOP
            self.manual.release()
        elif self.state == ESTOP and not estop:
            self.state = FAULT                      # 释放按钮后仍需人工复位
        al.set("E002", not i["DOOR_OK"], now)
        al.set("E003", not i["AIR_OK"], now)
        al.set("E401", not i["ROB_READY"] and i["DOOR_OK"], now)
        al.set("E601", not i["CRANE_READY"], now)
        for n, code in zip(MOTORS, ("E101", "E102", "E103", "E104")):
            no_fb = self._belt_fb[n](self.Q[n] and not i[f"{n}_RUN"], 3.0, dt)
            al.set(code, not i[f"{n}_OL_OK"] or no_fb, now)
        temp = iw["CNC_TEMP"] / 10
        hot = "E204" in al.active and al.active["E204"].cond
        al.set("E204", temp > self.par["temp_trip"] - (10 if hot else 0), now)
        al.set("W201", temp > self.par["temp_warn"], now)
        al.set("W202", self.cnc.tool_count >= self.par["tool_life"] * 0.9, now)
        al.set("W101", i["MAG_LOW"] and i["MAG_PRESENT"], now)
        al.set("W102", not i["MAG_PRESENT"], now)
        al.set("W401", i["BOX_RW_FULL"], now)
        al.set("W402", i["BOX_SC_FULL"], now)
        al.set("W501", not i["TOTE_STOCK"], now)
        al.set("W601", len(self.crane.rack) >= self.crane.capacity, now)

    def _homing(self, dt: float) -> None:
        """回原点：有未完成任务的设备保持原位，待启动后继续执行。"""
        self._home_t += dt
        i, h, w = self.I, self._home_step, self.W
        items = (("robot", "ROB", self.robot.step in (0, 1, 2, 5) and not i["ROB_GRIPPED"], {"ROB_JOB": 5}),
                 ("crane", "CRANE", self.crane.step in (0, 3) and not i["CRANE_LOADED"], {"CRANE_TASK": 3}))
        for name, px, allowed, words in items:
            if h[name] == 0:
                if i[f"{px}_HOME"] or not allowed or i[f"{px}_BUSY"]:
                    h[name] = 9
                elif not i[f"{px}_DONE"]:
                    w.update(words)
                    self._home_out[f"{px}_START"] = self._home_out[f"{px}_ENABLE"] = True
                    h[name] = 1
            elif h[name] == 1 and i[f"{px}_DONE"]:
                self._home_out[f"{px}_START"] = False
                h[name] = 2
            elif h[name] == 2 and not i[f"{px}_DONE"]:
                h[name] = 9
        if all(v == 9 for v in h.values()):
            self._home_out = {}
            self.homed, self.state = True, IDLE
            self.log("复位完成，产线就绪")
        elif self._home_t > 30:
            self._home_out = {}
            self.trip("E403" if h["robot"] != 9 else "E602")

    def _cold_comp(self) -> int:
        """主轴未到热平衡温度时伸长不足，工件偏大，按实测温度减小刀补。"""
        temp = self.IW["CNC_TEMP"] / 10
        if not self.par["cold_comp"] or temp <= 0:          # 0 表示尚未读到温度
            return 0
        return round(min(0.0, temp - WARM_TEMP) * WARM_GAIN)

    def _wear_comp(self) -> int:
        """刀具每加工一件尺寸约偏大 0.5 µm，按件数反向修正；新刀略偏小，因此以第 15 件为零点。

        只依据件数、不依据测量结果，并限制幅度：崩刃、冷却失效等异常仍会超差并报警。
        """
        if not self.par["wear_comp"]:
            return 0
        return round(max(-WEAR_MAX, (WEAR_BASE - self.cnc.tool_count) * WEAR_GAIN))

    def _outputs(self) -> None:
        q, par = self.Q, self.par
        q.update(self.O)
        on = self.active
        for n in MOTORS:
            q[n] = on
        for n in ("TC1", "TC2", "OC"):
            q[n] = q[n] and on
        q["CNC_ENABLE"] = q["ROB_ENABLE"] = q["CRANE_ENABLE"] = on
        q["CNC_COOLANT"] = q["CNC_COOLANT"] and on
        q["CAM_TRIG"] = q["CAM_TRIG"] and on
        if self.state == RESETTING:
            q.update(self._home_out)
        w = self.W
        w["CV_SPEED"] = round(par["cv_speed"] * 1000)
        w["CNC_FEED"], w["CNC_COMP"] = par["feed_override"], par["tool_comp"] + self._cold_comp() + self._wear_comp()
        w["ROB_SPEED"] = par["robot_speed"]
        w["ROB_JOG_AXIS"] = 0
        if self.order and self.cnc.part is None and not self.infeed:
            w["CNC_PROGRAM"] = self.order["product"]
        if self.mode == MANUAL and self.state not in (ESTOP, FAULT):
            self.manual.apply(q, w)
        q["DRIVE_PWR"] = self.state != ESTOP
        fault, slow = self.state in (FAULT, ESTOP), self._blink < 0.5
        q["LAMP_G"] = self.state == RUN or (self.state == STOPPING and slow)
        q["LAMP_Y"] = not fault and (self.state in (STOPPED, IDLE) or self.alarms.has_warn or (self.state == RESETTING and slow))
        q["LAMP_R"] = fault and (self.state == ESTOP or slow)
        q["BUZZER"] = fault and slow and any(not a.acked for a in self.alarms.active.values())
        self.QW.update(w)
