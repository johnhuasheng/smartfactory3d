"""PLC 运行时：固定周期扫描线程，连接 I/O 驱动、PLC 程序、虚拟工厂与记录服务。"""
from __future__ import annotations

import json
import queue
import threading
import time
import traceback
from concurrent.futures import Future
from typing import Any, Callable

from . import config
from .drivers.base import IODriver
from .drivers.factory import create_driver
from .plant.machine import PROGRAMS
from .plant.material import Part, Tote
from .plant.plant import FAULTS, Plant
from .plc import io_map, params
from .plc.alarms import DEFS as ALARM_DEFS
from .plc.program import STATE_TEXT, Program
from .services import devices, maintenance
from .services.orders import OrderManager
from .services.recorder import Recorder
from .services.report import Ledger
from .services.stats import Stats
from .services.trace import Tracer

SPEEDS = (1, 2, 5, 10)
HISTORY_PERIOD = 2.0
PURGE_PERIOD = 6 * 3600.0     # 清理过期历史数据的间隔（秒）
# 理论节拍 = 切削时间 + 辅助时间（装夹、开关门、主轴启停、进退刀、工件交换）
AUX_TIME = 9.5
SUPPLY_DELAY = 45.0        # 物流响应时间（秒）
UNFORCEABLE = {"ESTOP_OK", "DOOR_OK", "DRIVE_PWR"}


class Runtime:
    def __init__(self, db_path=config.DB_PATH, driver: str | IODriver = config.DRIVER, db: Recorder | None = None) -> None:
        self.db = db or Recorder(db_path)
        self.plant = Plant()
        self.driver = driver if isinstance(driver, IODriver) else create_driver(self.plant, driver)
        self.prog = Program(params.defaults())
        self.stats = Stats()
        self.ledger = Ledger(self.db)
        self.maint = maintenance.Maintenance(self.db)
        self.trace = Tracer(self.db)
        self.orders = OrderManager(self.prog, self._order_changed)
        self.force: dict[str, Any] = {}          # "DI:名称" -> 强制值
        self.speed = 1
        self.dt = config.SCAN_MS / 1000
        self.scan_us = self.scan_us_max = 0.0
        self.overruns = self.scan_errors = 0
        self._last_error = ""

        self._cmds: queue.Queue = queue.Queue()
        self._run = threading.Event()
        self._thread: threading.Thread | None = None
        self.publish: Callable[[str], None] = lambda msg: None
        self._dirty = {"orders": True, "warehouse": True, "params": False, "maint": False}
        self._logs: list[dict] = []
        self._hist_t = self._purge_t = 0.0
        self._last = dict.fromkeys(("frame", "status", "maint", "retain", "peak"), 0.0)     # 各类周期任务的上次执行时刻
        self._supply_t = 0.0
        self._last_energy = 0.0
        self._kind = "idle"
        self._restore()

    # ---------------- 数据恢复 ----------------
    def _restore(self) -> None:
        p, s = self.prog, self.plant
        for r in self.db.query("SELECT key,value FROM params"):
            if r["key"] in params.DEFS:
                p.par[r["key"]] = params.validate(r["key"], r["value"], {**p.par, "temp_warn": 0, "temp_trip": 999})
        keep = self.db.load_kv("retain") or {}
        # 仿真时钟只前进不后退，保证历史曲线时间轴单调；意外退出时以最后一条历史记录为准
        last = self.db.query("SELECT max(ts) ts FROM history")[0]["ts"] or 0
        p.now = max(time.time(), keep.get("now", 0) + 1, last + 1)
        self.stats.reset(p.now)
        if keep:
            self.stats.restore(keep["stats"])
            if "maint" in keep:
                self.maint.restore(keep["maint"])
            p.sn, p.cnc.tool_count = keep["sn"], keep["tool_count"]
            pl = keep["plant"]
            for k in ("blank_no", "part_no", "tote_no", "magazine", "tote_stock", "shipped_totes"):
                setattr(s, k, pl[k])
            s.cnc.wear, s.cnc.temp = pl["wear"], pl["temp"]
            s.boxes = {int(k): [Part(0, x, 200, machined=1) for x in v] for k, v in pl["boxes"].items()}
        orders = self.db.query("SELECT * FROM orders ORDER BY id")
        self.orders.load(orders)
        if not orders:
            self.orders.seed()
        for r in self.db.query("SELECT * FROM inventory"):
            slot = (r["col"], r["level"])
            p.crane.rack[slot] = dict(order=r["order_id"], product=r["product"], qty=r["qty"], sns=json.loads(r["sns"]), time=r["time"])
            s.rack[slot] = Tote(0, parts=[Part(0, r["product"], 200, machined=1) if k < r["qty"] else None for k in range(4)])
        self.db.run("UPDATE alarms SET cleared=? WHERE cleared IS NULL", (p.now,))
        self.trace.close_open(p.now)
        self.db.purge(p.now)
        self._purge_t = p.now

    def _save_retain(self) -> None:
        p, s = self.prog, self.plant
        self.db.save_kv("retain", dict(
            now=p.now, sn=p.sn, tool_count=p.cnc.tool_count, stats=self.stats.dump(), maint=self.maint.dump(),
            plant=dict(blank_no=s.blank_no, part_no=s.part_no, tote_no=s.tote_no, magazine=s.magazine, tote_stock=s.tote_stock,
                       shipped_totes=s.shipped_totes, wear=s.cnc.wear, temp=s.cnc.temp,
                       boxes={k: [x.product for x in v] for k, v in s.boxes.items()})))

    # ---------------- 单次扫描 ----------------
    def step(self) -> None:
        dt, p = self.dt, self.prog
        self.driver.read(p.I, p.IW)
        self._apply_force("DI", p.I)
        self._apply_force("AI", p.IW)
        p.scan(dt)
        self._apply_force("DO", p.Q)
        self._apply_force("AO", p.QW)
        self.driver.write(p.Q, p.QW)
        self.plant.step(dt, p.Q, p.QW)       # 外部驱动时虚拟工厂作为画面跟随模型
        self.orders.tick()
        self._logistics(dt)
        self.maint.tick(dt, p.I, p.IW, p.state == "run")
        p.alarms.set("W701", self.maint.due, p.now)
        self._events()
        e = self.plant.energy
        self._kind = self.ledger.classify(p.state, p.order is None and p.wip == 0)
        self.stats.tick(dt, self._kind, e - self._last_energy)
        self.ledger.tick(dt, p.now, self._kind, e - self._last_energy, p.alarms.active)
        self._last_energy = e
        if p.now - self._hist_t >= HISTORY_PERIOD:
            self._hist_t = p.now
            self._sample()
            self.ledger.flush(p.now)
        if p.now - self._purge_t >= PURGE_PERIOD:
            self._purge_t = p.now
            self.db.purge(p.now)

    def _logistics(self, dt: float) -> None:
        """物流补给：模拟物料员响应低料位、空箱不足和不合格品满箱信号。"""
        s, i = self.plant, self.prog.I
        need = {"refill_blanks": i["MAG_LOW"], "refill_totes": s.tote_stock <= 2,
                "empty_rework": i["BOX_RW_FULL"], "empty_scrap": i["BOX_SC_FULL"]}
        if self.driver.external or not self.prog.par["auto_supply"] or not self.prog.running or not any(need.values()):
            self._supply_t = 0.0
            return
        self._supply_t += dt
        if self._supply_t >= SUPPLY_DELAY:
            self._supply_t = 0.0
            for name, on in need.items():
                if on:
                    self.site_action(name, "物流补给：")

    def _apply_force(self, kind: str, image: dict) -> None:
        if self.force:
            for key, v in self.force.items():
                k, name = key.split(":")
                if k == kind:
                    image[name] = v

    def _order_changed(self, o: dict) -> None:
        self.db.save_order(o)
        self._dirty["orders"] = True

    def _events(self) -> None:
        p = self.prog
        for kind, code, t in p.alarms.events:
            self.db.alarm_event(kind, code, t, ALARM_DEFS[code])
        p.alarms.events.clear()
        if not p.events:
            return
        events, p.events = p.events, []
        counted = False
        for ev in events:
            k = ev[0]
            if k == "log":
                self._log(ev[1], ev[2], ev[3])
            elif k == "order":
                self._order_changed(self.orders.orders[ev[1]])
            elif k == "inspected":
                r = ev[1]
                self.stats.on_inspected(r["result"], PROGRAMS[r["product"]]["time"] + AUX_TIME)
                self.db.run("INSERT OR REPLACE INTO parts VALUES(?,?,?,?,?,?,?,?,?)",
                            (r["sn"], r["order_no"], r["product"], r["result"], r["dev"], r.get("temp"), r.get("tool"), r["t_in"], r["t_out"]))
                self.trace.inspected(r)
                if r["order"] in self.orders.orders:
                    self._order_changed(self.orders.orders[r["order"]])
            elif k == "sorted":
                self.trace.sorted(ev[1])
                if ev[1]["order"] in self.orders.orders:
                    self._order_changed(self.orders.orders[ev[1]["order"]])
            elif k == "stored":
                (c, l), j = ev[1], ev[2]
                self.stats.stored += j["qty"]
                self.trace.stored(j["sns"], (c, l), ev[3])
                self.db.run("INSERT OR REPLACE INTO inventory VALUES(?,?,?,?,?,?,?)", (c, l, j["order"], j["product"], j["qty"], json.dumps(j["sns"]), ev[3]))
                self.db.run("INSERT INTO movements(ts,kind,col,level,product,qty) VALUES(?,?,?,?,?,?)", (ev[3], "in", c, l, j["product"], j["qty"]))
                self._dirty["warehouse"] = True
            elif k == "shipped":
                (c, l), j = ev[1], ev[2]
                self.stats.shipped += j["qty"]
                self.trace.shipped(j["sns"], ev[3])
                self.db.run("DELETE FROM inventory WHERE col=? AND level=?", (c, l))
                self.db.run("INSERT INTO movements(ts,kind,col,level,product,qty) VALUES(?,?,?,?,?,?)", (ev[3], "out", c, l, j["product"], j["qty"]))
                self._dirty["warehouse"] = True
            elif k == "cleared":
                self.trace.cleared(ev[1], ev[2])
            counted = counted or k in ("inspected", "stored", "shipped")
        if counted:         # 与产量记录同批保存累计值，窗口被直接关闭时两者仍一致
            self._save_retain()

    def _log(self, kind: str, text: str, t: float) -> None:
        self.db.run("INSERT INTO logs(ts,kind,text) VALUES(?,?,?)", (t, kind, text))
        self._logs.append(dict(ts=t, kind=kind, text=text))

    def _sample(self) -> None:
        p, st, iw = self.prog, self.stats, self.prog.IW
        self.db.run("INSERT OR REPLACE INTO history VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (p.now, "wait" if self._kind == "wait" else p.state, st.total, st.ok, st.yield_rate, st.takt, 3600 / st.takt if st.takt else None, p.wip,
                     iw["CNC_TEMP"] / 10, iw["CNC_LOAD"] / 10, p.cnc.tool_count, iw["AIR_KPA"], iw["POWER_KW"] / 100, len(p.crane.rack)))

    # ---------------- 对外指令（线程安全） ----------------
    def call(self, fn: Callable[[], Any]) -> Future:
        """把操作排入扫描线程，在下一个扫描周期开始前执行。"""
        f: Future = Future()
        self._cmds.put((fn, f))
        return f

    def _drain(self) -> None:
        while True:
            try:
                fn, f = self._cmds.get_nowait()
            except queue.Empty:
                return
            if not f.set_running_or_notify_cancel():     # 请求方已断开
                continue
            try:
                f.set_result(fn())
            except Exception as e:
                f.set_exception(e)

    def set_params(self, changes: dict) -> tuple[bool, str]:
        cur = dict(self.prog.par)
        for k, v in changes.items():        # 全部校验通过后才一次性生效
            cur[k] = params.validate(k, v, {**cur, **{x: float(y) for x, y in changes.items() if x in params.DEFS}})
        for k in changes:
            old, new = self.prog.par[k], cur[k]
            if old != new:
                self.prog.par[k] = new
                self.db.save_param(k, new)
                d = params.DEFS[k]
                self.prog.log(f"参数修改：{d[1]} {old:g} → {new:g} {d[6]}", "operate")
        self._dirty["params"] = True
        return True, "参数已保存并生效"

    def set_fault(self, key: str, on: bool) -> tuple[bool, str]:
        if self.driver.external:
            return False, "已连接外部设备，不能注入虚拟故障"
        if key not in FAULTS:
            return False, "未知故障"
        (self.plant.faults.add if on else self.plant.faults.discard)(key)
        if key == "tool_broken" and not on:
            self.plant.cnc.wear, self.prog.cnc.tool_count = 0.0, 0     # 维修更换新刀
        name = FAULTS[key][1]
        self.prog.log(f"{'注入故障' if on else '故障已排除'}：{name}", "operate")
        return True, f"{'已注入' if on else '已排除'}：{name}"

    def site_action(self, name: str, who: str = "") -> tuple[bool, str]:
        if self.driver.external:
            return False, "已连接外部设备，请在现场操作"
        s = self.plant
        if name in ("empty_rework", "empty_scrap") and self.prog.I["ROB_BUSY"] and self.prog.robot.step == 4:
            return False, "联锁：机器人正在放件，请稍候"
        acts = {"refill_blanks": lambda: f"料仓补料 {s.refill_blanks()} 件", "refill_totes": lambda: f"补充空箱 {s.refill_totes()} 个",
                "empty_rework": lambda: f"清空返修箱，取走 {s.empty_box(3)} 件", "empty_scrap": lambda: f"清空报废箱，取走 {s.empty_box(4)} 件"}
        if name not in acts:
            return False, "未知操作"
        msg = acts[name]()
        self.prog.log(who + msg, "event" if who else "operate")
        return True, msg

    def clear_line(self) -> tuple[bool, str]:
        ok, msg = self.prog.can_clear()
        if not ok:
            return ok, msg
        if self.driver.external:
            info = dict(parts=self.prog.wip, totes=0)
        else:
            info = self.plant.clear_line()
        self.prog.clear_tracking()
        msg = f"清线完成：移走在制品 {info['parts']} 件、料箱 {info['totes']} 个，请复位后启动"
        self.prog.log(msg, "operate")
        return True, msg

    def set_force(self, tag: str, value: Any) -> tuple[bool, str]:
        t = io_map.BY_NAME.get(tag)
        if t is None:
            return False, "变量不存在"
        if t.name in UNFORCEABLE:
            return False, "安全回路信号不允许强制"
        if value is None:
            self.force.pop(tag, None)
            self.prog.log(f"取消强制：{t.addr} {t.desc}", "operate")
            return True, f"已取消强制 {t.addr}"
        self.force[tag] = bool(value) if t.kind in ("DI", "DO") else int(value)
        self.prog.log(f"强制变量：{t.addr} {t.desc} = {self.force[tag]}", "operate")
        return True, f"已强制 {t.addr}"

    def request_ship(self, col: int, level: int) -> tuple[bool, str]:
        c = self.prog.crane
        if (col, level) not in c.rack:
            return False, "该货位没有料箱"
        if (col, level) in c.requests or (c.step == 2 and c.slot == (col, level)):
            return False, "该货位已在出库队列中"
        c.requests.append((col, level))
        self.prog.log(f"出库请求：{col} 列 {level} 层", "operate")
        self._dirty["warehouse"] = True
        return True, "已加入出库队列" + ("" if self.prog.running else "，自动运行后执行")

    def maint_done(self, key: str, note: str) -> tuple[bool, str]:
        if key not in maintenance.ITEMS:
            return False, "未知保养项目"
        if self.prog.active or self.prog.state == "resetting":
            return False, "产线运行中不能保养，请先停止"
        text = self.maint.done(key, note.strip()[:60], self.prog.now)
        self.prog.log(f"保养完成，{text}", "operate")
        self._dirty["maint"] = True
        return True, f"已登记，{text}"

    def maint_interval(self, key: str, value: float) -> tuple[bool, str]:
        if key not in maintenance.ITEMS:
            return False, "未知保养项目"
        self.maint.set_interval(key, value)
        d = maintenance.ITEMS[key]
        self.prog.log(f"保养周期修改：{devices.NAMES[d[0]]}，{d[1]} {value:g} {d[3]}", "operate")
        self._dirty["maint"] = True
        return True, "保养周期已保存"

    def set_speed(self, k: int) -> tuple[bool, str]:
        if k not in SPEEDS:
            return False, "仿真倍速只能为 1、2、5、10"
        if self.driver.external:
            return False, "连接外部设备时只能以实时速度运行"
        self.speed = k
        return True, f"仿真速度 {k}×"

    def reset_stats(self) -> tuple[bool, str]:
        self.stats.reset(self.prog.now)
        self.prog.log("产量统计清零", "operate")
        return True, "统计已清零，重新开始计数"

    # ---------------- 推送消息 ----------------
    def status_msg(self) -> dict:
        p, s = self.prog, self.plant
        o = p.order
        return dict(
            t="status", now=p.now, state=p.state, state_text=STATE_TEXT[p.state], mode=p.mode, homed=p.homed, track_lost=p.track_lost,
            estop=p.soft_estop, kpi=self.stats.snapshot(), wip=p.wip, order=o and dict(o),
            stations=[x.status() for x in p.stations], plc=p.monitor(), devices=devices.summarize(p), alarms=p.alarms.list(),
            di=[int(p.I[t.name]) for t in io_map.DI], do=[int(p.Q[t.name]) for t in io_map.DO],
            ai=[p.IW[t.name] for t in io_map.AI], ao=[p.QW[t.name] for t in io_map.AO], force=self.force,
            faults=sorted(s.faults), manual=p.manual.status(),
            twin=dict(wear=round(s.cnc.wear, 3), tool=p.cnc.tool_count, cnc_cycle=round(p.cnc.last_cycle, 1), progress=round(s.cnc.progress, 3),
                      tcp=[round(v, 3) for v in s.robot.tcp], rob_speed=round(s.robot.speed_deg, 1), crane_v=round(abs(s.crane.x.vel), 2),
                      hours={n: round(m.running_hours, 2) for n, m in s.belts.items()}, speeds={n: round(m.speed, 2) for n, m in s.belts.items()},
                      boxes=[len(s.boxes[3]), len(s.boxes[4])], compressor=s.compressor, energy=round(s.energy, 3), tote=len(p.tote.items)),
            sys=dict(scan_ms=config.SCAN_MS, scan_us=round(self.scan_us), scan_us_max=round(self.scan_us_max), scans=p.scan_count,
                     speed=self.speed, overruns=self.overruns, driver=self.driver.status()))

    def warehouse_msg(self) -> dict:
        c = self.prog.crane
        return dict(t="warehouse", rack=[dict(col=k[0], level=k[1], product=v["product"], qty=v["qty"], time=v["time"],
                                              order=self.orders.orders.get(v["order"], {}).get("no", ""), sns=v["sns"]) for k, v in c.rack.items()],
                    requests=[list(r) for r in c.requests])

    def orders_msg(self) -> dict:
        return dict(t="orders", orders=self.orders.list())

    def params_msg(self) -> dict:
        return dict(t="params", params=params.describe(self.prog.par))

    def maint_msg(self) -> dict:
        return dict(t="maint", items=self.maint.list())

    def full_state(self) -> list[str]:
        return [self._enc(m) for m in (self.params_msg(), self.orders_msg(), self.warehouse_msg(), self.maint_msg(), self.status_msg())]

    @staticmethod
    def _enc(m: dict) -> str:
        return json.dumps(m, ensure_ascii=False, separators=(",", ":"))

    # ---------------- 扫描线程 ----------------
    def _scan_error(self, e: Exception) -> None:
        """扫描异常：停机并报警，扫描线程保持运行，便于查看原因和复位。"""
        self.scan_errors += 1
        text = f"{type(e).__name__}: {e}"
        if text != self._last_error:        # 相同异常只记录一次，避免刷屏
            self._last_error = text
            traceback.print_exc()
            self._log("event", f"PLC 扫描异常：{text}", self.prog.now)
        self.prog.halt("E004")
        try:
            self.driver.write(self.prog.Q, self.prog.QW)
        except Exception:
            pass

    def start(self) -> None:
        self.driver.start()
        self._run.set()
        self._thread = threading.Thread(target=self._loop, name="plc-scan", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._run.clear()
        if self._thread:
            self._thread.join(3)
        self.driver.stop()
        self._save_retain()
        self.db.close()

    def cycle(self, scans: int | None = None) -> None:
        """一个运行周期：执行排队指令、扫描、推送消息。由扫描线程或网页在线版的定时器调用。"""
        clock = time.perf_counter
        self._drain()
        try:
            for _ in range(self.speed if scans is None else scans):
                t0 = clock()
                self.step()
                us = (clock() - t0) * 1e6
                self.scan_us += (us - self.scan_us) * 0.05
                self.scan_us_max = max(self.scan_us_max, us)
        except Exception as e:
            self._scan_error(e)
        now, last = clock(), self._last
        if now - last["frame"] >= 1 / config.FRAME_HZ - 0.002:
            last["frame"] = now
            self.publish(self._enc({"t": "frame", "ts": round(self.prog.now, 3), **self.plant.frame()}))
        if now - last["status"] >= 0.25:
            last["status"] = now
            self.publish(self._enc(self.status_msg()))
            if now - last["maint"] >= 2:         # 保养用量变化缓慢，低频推送
                last["maint"], self._dirty["maint"] = now, True
            for k in ("orders", "warehouse", "params", "maint"):
                if self._dirty[k]:
                    self._dirty[k] = False
                    self.publish(self._enc(getattr(self, f"{k}_msg")()))
            if self._logs:
                self.publish(self._enc(dict(t="logs", logs=self._logs)))
                self._logs = []
        if now - last["retain"] > 2:
            last["retain"] = now
            self._save_retain()
        if now - last["peak"] > 10:
            last["peak"], self.scan_us_max = now, 0.0

    def _loop(self) -> None:
        clock = time.perf_counter
        nxt = clock()
        while self._run.is_set():
            self.cycle()
            nxt += self.dt
            wait = nxt - clock()
            if wait > 0:
                time.sleep(wait)
            elif wait < -0.25:              # 严重超时：丢弃积压，避免追赶造成动作突跳
                self.overruns += 1
                nxt = clock()
