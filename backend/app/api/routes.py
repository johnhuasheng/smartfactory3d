"""REST 接口。所有写操作都排入 PLC 扫描线程执行，保证数据一致。"""
from __future__ import annotations

import asyncio
import csv
import io
import time
from typing import Any, Callable, Iterator, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..plant import layout
from ..plant.machine import PROGRAMS
from ..plant.plant import FAULTS
from ..plc import alarms, io_map, manual, params
from ..runtime import AUX_TIME, SPEEDS, Runtime
from ..services import report as reports, trace
from ..services.devices import DEVICES, NAMES
from ..services.orders import OrderError

router = APIRouter(prefix="/api")


def rt(req: Request) -> Runtime:
    return req.app.state.runtime


async def execute(req: Request, fn: Callable[[], Any]) -> dict:
    """在扫描线程执行操作；联锁或条件不满足返回 409 与中文原因。"""
    try:
        r = await asyncio.wait_for(asyncio.wrap_future(rt(req).call(fn)), 5)
    except (ValueError, OrderError) as e:
        raise HTTPException(400, str(e))
    except asyncio.TimeoutError:
        raise HTTPException(503, "PLC 运行时无响应")
    if isinstance(r, tuple):
        if not r[0]:
            raise HTTPException(409, r[1])
        return dict(ok=True, message=r[1])
    return dict(ok=True, message="操作成功", data=r)


@router.get("/config")
def get_config(req: Request) -> dict:
    return dict(
        layout=layout.as_dict(), tags=[t.as_dict() for t in io_map.ALL],
        products=[dict(id=k, **v) for k, v in PROGRAMS.items()],
        devices=[dict(id=a, name=b) for a, b in DEVICES],
        faults=[dict(id=k, device=v[0], name=v[1], effect=v[2]) for k, v in FAULTS.items()],
        steps={x.name: list(x.steps.values()) for x in rt(req).prog.stations},
        manual=[dict(id=k, name=v[0]) for k, v in manual.SWITCHES.items()],
        speeds=SPEEDS, driver=rt(req).driver.status())


# ---------------- 运行控制 ----------------
@router.post("/control/{action}")
async def control(req: Request, action: Literal["start", "stop", "reset", "estop", "estop_release", "auto", "manual", "clear"]) -> dict:
    r = rt(req)
    p = r.prog
    fn = {"start": p.cmd_start, "stop": p.cmd_stop, "reset": p.cmd_reset, "estop": lambda: p.cmd_estop(True),
          "estop_release": lambda: p.cmd_estop(False), "auto": lambda: p.cmd_mode("auto"),
          "manual": lambda: p.cmd_mode("manual"), "clear": r.clear_line}[action]
    return await execute(req, fn)


class SwitchBody(BaseModel):
    name: str
    on: bool


class TaskBody(BaseModel):
    name: str
    col: int = 0
    level: int = 0


class JogBody(BaseModel):
    axis: int = Field(ge=-6, le=6)


@router.post("/manual/switch")
async def manual_switch(req: Request, b: SwitchBody) -> dict:
    return await execute(req, lambda: rt(req).prog.manual.switch(b.name, b.on))


@router.post("/manual/task")
async def manual_task(req: Request, b: TaskBody) -> dict:
    return await execute(req, lambda: rt(req).prog.manual.run_task(b.name, col=b.col, level=b.level))


@router.post("/manual/jog")
async def manual_jog(req: Request, b: JogBody) -> dict:
    return await execute(req, lambda: rt(req).prog.manual.set_jog(b.axis))


# ---------------- 故障、现场操作、仿真 ----------------
class FaultBody(BaseModel):
    id: str
    on: bool


@router.post("/faults")
async def fault(req: Request, b: FaultBody) -> dict:
    return await execute(req, lambda: rt(req).set_fault(b.id, b.on))


@router.post("/site/{action}")
async def site(req: Request, action: str) -> dict:
    return await execute(req, lambda: rt(req).site_action(action))


class SpeedBody(BaseModel):
    speed: int


@router.post("/sim/speed")
async def sim_speed(req: Request, b: SpeedBody) -> dict:
    return await execute(req, lambda: rt(req).set_speed(b.speed))


@router.post("/stats/reset")
async def stats_reset(req: Request) -> dict:
    return await execute(req, rt(req).reset_stats)


# ---------------- 参数与 I/O ----------------
@router.get("/params")
def get_params(req: Request) -> list[dict]:
    return params.describe(rt(req).prog.par)


@router.post("/params")
async def set_params(req: Request, b: dict[str, float]) -> dict:
    return await execute(req, lambda: rt(req).set_params(b))


class ForceBody(BaseModel):
    tag: str
    value: bool | int | None = None


@router.post("/io/force")
async def io_force(req: Request, b: ForceBody) -> dict:
    return await execute(req, lambda: rt(req).set_force(b.tag, b.value))


# ---------------- 设备保养 ----------------
class MaintDone(BaseModel):
    note: str = Field("", max_length=60)


class MaintInterval(BaseModel):
    interval: float


@router.get("/maintenance/log")
def maint_log(req: Request, limit: int = 200) -> list[dict]:
    return rt(req).maint.log(min(limit, 1000))


@router.post("/maintenance/{key}/done")
async def maint_done(req: Request, key: str, b: MaintDone) -> dict:
    return await execute(req, lambda: rt(req).maint_done(key, b.note))


@router.put("/maintenance/{key}/interval")
async def maint_interval(req: Request, key: str, b: MaintInterval) -> dict:
    return await execute(req, lambda: rt(req).maint_interval(key, b.interval))


# ---------------- 生产任务与仓库 ----------------
class OrderBody(BaseModel):
    product: int
    qty: int
    priority: int = 5
    note: str = ""


class PriorityBody(BaseModel):
    priority: int


@router.get("/orders")
def list_orders(req: Request) -> list[dict]:
    return rt(req).orders.list()


@router.post("/orders")
async def create_order(req: Request, b: OrderBody) -> dict:
    r = await execute(req, lambda: dict(rt(req).orders.create(b.product, b.qty, b.priority, b.note)))
    r["message"] = f"已创建任务 {r['data']['no']}"
    return r


@router.post("/orders/{oid}/{action}")
async def order_action(req: Request, oid: int, action: Literal["pause", "cancel"]) -> dict:
    o = rt(req).orders
    return await execute(req, lambda: (o.pause if action == "pause" else o.cancel)(oid))


@router.put("/orders/{oid}/priority")
async def order_priority(req: Request, oid: int, b: PriorityBody) -> dict:
    return await execute(req, lambda: rt(req).orders.set_priority(oid, b.priority))


class SlotBody(BaseModel):
    col: int
    level: int


@router.post("/warehouse/ship")
async def ship(req: Request, b: SlotBody) -> dict:
    return await execute(req, lambda: rt(req).request_ship(b.col, b.level))


# ---------------- 报警 ----------------
@router.post("/alarms/ack")
async def ack(req: Request, code: str | None = None) -> dict:
    p = rt(req).prog
    n = await execute(req, lambda: p.alarms.ack(code, p.now))
    return dict(ok=True, message=f"已确认 {n['data']} 条报警" if n["data"] else "没有未确认的报警")


@router.get("/alarms")
def alarm_history(req: Request, limit: int = 200, level: str = "") -> list[dict]:
    where = "WHERE level=?" if level in ("fault", "warn") else ""
    rows = rt(req).db.query(f"SELECT * FROM alarms {where} ORDER BY id DESC LIMIT ?", ((level,) if where else ()) + (min(limit, 1000),))
    for r in rows:
        r["hint"], r["device_name"] = alarms.DEFS.get(r["code"], ("", "", "", ""))[3], NAMES.get(r["device"], r["device"])
    return rows


# ---------------- 历史数据 ----------------
@router.get("/history")
def history(req: Request, minutes: float = 10) -> list[dict]:
    r = rt(req)
    now = r.prog.now
    return r.db.history(now - max(1, min(minutes, 43200)) * 60, now)


@router.get("/parts")
def parts(req: Request, limit: int = 100, result: str = "") -> list[dict]:
    where = "WHERE result=?" if result in ("OK", "RW", "SC") else ""
    return rt(req).db.query(f"SELECT * FROM parts {where} ORDER BY sn DESC LIMIT ?", ((result,) if where else ()) + (min(limit, 2000),))


@router.get("/parts/{sn}")
def part_trace(req: Request, sn: int) -> dict:
    r = rt(req)
    d = trace.detail(r.db, sn, r.prog.now)
    if d is None:
        raise HTTPException(404, f"没有序列号 {sn} 的检测记录")
    return d


@router.get("/logs")
def logs(req: Request, limit: int = 100) -> list[dict]:
    return rt(req).db.query("SELECT ts,kind,text FROM logs ORDER BY id DESC LIMIT ?", (min(limit, 1000),))


EXPORTS = {
    "parts": ("SELECT p.*, t.load_avg, t.t_store, t.col, t.level, t.t_ship FROM parts p LEFT JOIN trace t ON t.sn=p.sn ORDER BY p.sn",
              ["序列号", "任务号", "产品", "判定", "尺寸偏差µm", "主轴温度℃", "刀具计数", "上料时间", "检测时间", "平均负载%",
               "入库时间", "货位列", "货位层", "出库时间"]),
    "alarms": ("SELECT * FROM alarms ORDER BY id", ["编号", "代码", "级别", "设备", "内容", "发生时间", "清除时间", "确认时间"]),
    "history": ("SELECT * FROM history ORDER BY ts", ["时间", "状态", "检测总数", "合格数", "合格率", "平均节拍s", "小时产能", "在制品", "主轴温度℃",
                                                      "主轴负载%", "刀具计数", "气压kPa", "功率kW", "库存箱数"]),
}
TIME_COLS = {"t_in", "t_out", "raised", "cleared", "acked", "ts", "t_store", "t_ship"}
TEXT = {"OK": "合格", "RW": "返修", "SC": "报废", "fault": "故障", "warn": "警告", "wait": "无任务", "run": "自动运行", "stopping": "停止中",
        "stopped": "已停止", "resetting": "复位中", "idle": "就绪", "estop": "急停"}


def export_row(r) -> list:
    row = []
    for k in r.keys():
        v = r[k]
        if k in TIME_COLS and v:
            v = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(v))
        elif k == "product":
            v = PROGRAMS.get(v, {}).get("name", v)
        elif k == "device":
            v = NAMES.get(v, v)
        row.append(TEXT.get(v, v) if isinstance(v, str) else v)
    return row


def make_report(req: Request, by: str, count: int) -> dict:
    r = rt(req)
    d = reports.build(r.db, r.prog.now, by, count, {k: v["time"] + AUX_TIME for k, v in PROGRAMS.items()})
    for x in d["reasons"]:
        x["device_name"] = NAMES.get(x["device"], x["device"])
    return d


@router.get("/report")
def report(req: Request, by: Literal["hour", "day"] = "hour", count: int = 24) -> dict:
    return make_report(req, by, count)


@router.get("/export/report.csv")
def export_report(req: Request, by: Literal["hour", "day"] = "hour", count: int = 24) -> StreamingResponse:
    d = make_report(req, by, count)
    fmt = "%Y-%m-%d %H:00" if by == "hour" else "%Y-%m-%d"
    pct = lambda v: "" if v is None else f"{v:.2%}"
    mins = lambda v: round(v / 60, 1)
    line = lambda name, r: [name, r["total"], r["ok"], r["rework"], r["scrap"], pct(r["yield_"]), "" if r["takt"] is None else r["takt"], mins(r["run"]),
                            mins(r["wait"]), mins(r["fault"]), mins(r["idle"]), pct(r["a"]), pct(r["p"]), pct(r["oee"]), r["stored"], r["shipped"], r["energy"]]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["时段", "检测产量", "合格", "返修", "报废", "合格率", "平均节拍s", "生产min", "无任务min", "故障min", "待机min", "时间开动率",
                "性能开动率", "OEE", "入库件数", "出库件数", "能耗kWh"])
    for r in d["rows"]:
        w.writerow(line(time.strftime(fmt, time.localtime(r["t"])), r))
    w.writerow(line("合计", d["total"]))
    w.writerow([])
    w.writerow(["停机原因", "代码", "设备", "次数", "时长min"])
    for x in d["reasons"]:
        w.writerow([x["text"], x["code"], x["device_name"], x["count"], mins(x["seconds"])])
    return StreamingResponse(iter(["\ufeff" + buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="smartfactory_report_{by}.csv"'})


@router.get("/export/{name}.csv")
def export(req: Request, name: Literal["parts", "alarms", "history"]) -> StreamingResponse:
    """分块输出，历史数据量很大时也不占用大量内存。"""
    sql, head = EXPORTS[name]
    db = rt(req).db

    def chunks() -> Iterator[str]:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(head)
        yield "\ufeff"
        for n, r in enumerate(db.stream(sql), 1):
            w.writerow(export_row(r))
            if n % 500 == 0:
                yield buf.getvalue()
                buf.seek(0)
                buf.truncate()
        yield buf.getvalue()

    return StreamingResponse(chunks(), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="smartfactory_{name}.csv"'})
