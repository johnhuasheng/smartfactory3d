"""单件追溯：保存每个工件经过各工站的时间与当时的工艺参数，可按序列号还原全过程。"""
from __future__ import annotations

from ..plc.alarms import DEFS
from .devices import NAMES
from .recorder import Recorder

COLS = ("sn", "t_load", "t_cut0", "t_cut1", "load_avg", "load_max", "feed", "comp", "retry", "t_pick", "t_place", "slot",
        "t_store", "col", "level", "t_ship", "t_clear")
BOX = {"RW": "返修箱", "SC": "报废箱"}


class Tracer:
    """接收 PLC 事件并写入追溯记录。"""

    def __init__(self, db: Recorder) -> None:
        self.db = db

    def inspected(self, p: dict) -> None:
        d = {k: p.get(k) for k in COLS}
        self.db.run(f"INSERT OR REPLACE INTO trace({','.join(COLS)}) VALUES({','.join('?' * len(COLS))})", tuple(d.values()))

    def sorted(self, p: dict) -> None:
        self.db.run("UPDATE trace SET t_pick=?,t_place=?,retry=?,slot=? WHERE sn=?",
                    (p.get("t_pick"), p.get("t_place"), p.get("retry", 0), p.get("slot"), p["sn"]))

    def _batch(self, sets: str, args: tuple, sns: list[int]) -> None:
        if sns:
            self.db.run(f"UPDATE trace SET {sets} WHERE sn IN ({','.join('?' * len(sns))})", (*args, *sns))

    def stored(self, sns: list[int], slot: tuple[int, int], t: float) -> None:
        self._batch("t_store=?,col=?,level=?", (t, *slot), sns)

    def shipped(self, sns: list[int], t: float) -> None:
        self._batch("t_ship=?", (t,), sns)

    def cleared(self, sns: list[int], t: float) -> None:
        self._batch("t_clear=?", (t,), sns)

    def close_open(self, t: float) -> None:
        """程序重新启动后产线为空，上次尚未入库或装箱的工件按移出产线处理。"""
        self.db.run("UPDATE trace SET t_clear=? WHERE t_clear IS NULL AND t_store IS NULL AND NOT"
                    " (t_place IS NOT NULL AND sn IN (SELECT sn FROM parts WHERE result<>'OK'))", (t,))


def detail(db: Recorder, sn: int, now: float) -> dict | None:
    """单件全过程：按时间排列的工步，以及该件在线期间发生的报警。"""
    rows = db.query("SELECT p.*, " + ",".join(f"t.{c}" for c in COLS[1:]) + " FROM parts p LEFT JOIN trace t ON t.sn=p.sn WHERE p.sn=?", (sn,))
    if not rows:
        return None
    r = rows[0]
    steps: list[dict] = []

    def add(t: float | None, device: str, text: str, *info: str) -> None:
        if t:
            steps.append(dict(t=t, device=device, device_name=NAMES[device], text=text, info=[x for x in info if x]))

    add(r["t_in"], "feeder", "坯料上线", f"任务 {r['order_no']}")
    add(r["t_load"], "cnc", "进入加工位")
    add(r["t_cut0"], "cnc", "夹紧关门，开始加工", r["feed"] and f"进给倍率 {r['feed']}%", r["comp"] is not None and f"尺寸补偿 {r['comp']:+d} µm")
    add(r["t_cut1"], "cnc", "加工完成", r["load_avg"] and f"主轴负载平均 {r['load_avg']:.1f}%，最大 {r['load_max']:.1f}%",
        f"主轴温度 {r['spindle_temp']:.1f} ℃，刀具第 {r['tool_count']} 件" if r["spindle_temp"] is not None else "")
    add(r["t_out"], "vision", {"OK": "检测合格", "RW": "检测判定返修", "SC": "检测判定报废"}[r["result"]], f"尺寸偏差 {r['dev']:+.1f} µm")
    add(r["t_pick"], "robot", "机器人抓取", r["retry"] and f"重试 {r['retry']} 次")
    if r["result"] == "OK":
        add(r["t_place"], "tote", "装入料箱", r["slot"] and f"箱内第 {r['slot']} 位")
        add(r["t_store"], "rack", "入库", r["col"] and f"{r['col']} 列 {r['level']} 层")
        add(r["t_ship"], "outbound", "出库")
    else:
        add(r["t_place"], "rework" if r["result"] == "RW" else "scrap", f"放入{BOX[r['result']]}")
    add(r["t_clear"], "plc", "清线或程序重启，移出产线")

    done = r["t_clear"] or (r["t_store"] if r["result"] == "OK" else r["t_place"])
    if not r["t_cut0"]:                  # 早期版本的记录没有工步时间，只统计到检测
        done = r["t_out"]
    end = done or now
    alarms = db.query("SELECT code,level,device,text,raised,cleared FROM alarms WHERE raised<=? AND (cleared IS NULL OR cleared>=?) ORDER BY id LIMIT 50",
                      (end, r["t_in"]))
    for a in alarms:
        a["device_name"], a["level"] = NAMES.get(a["device"], a["device"]), DEFS.get(a["code"], (a["level"],))[0]
    place = ("已移出产线" if r["t_clear"] else "已出库" if r["t_ship"] else f"立体仓库 {r['col']} 列 {r['level']} 层" if r["t_store"]
             else BOX.get(r["result"], "料箱线") if r["t_place"] else "产线上" if r["t_cut0"] else "未记录")
    return dict(sn=sn, order_no=r["order_no"], product=r["product"], result=r["result"], dev=r["dev"], place=place,
                seconds=round(end - r["t_in"], 1), finished=bool(done), steps=steps, alarms=alarms)
