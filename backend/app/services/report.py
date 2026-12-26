"""生产报表：按小时累计各状态时长与能耗，记录每次停机的原因，并汇总成小时报或日报。

产量来自逐件检测记录（parts），时长来自扫描周期累计（hourly），停机原因来自停机记录（stops）。
三者都不受界面“统计清零”影响。
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta

from ..plc.alarms import DEFS, FAULT
from .recorder import Recorder

TIMES = ("run", "wait", "fault", "idle")
RESULTS = {"OK": "ok", "RW": "rework", "SC": "scrap"}
MAX_COUNT = {"hour": 72, "day": 30}


def hour_start(t: float) -> int:
    lt = time.localtime(t)
    return int(t) - lt.tm_min * 60 - lt.tm_sec


class Ledger:
    """在扫描线程中累计时长。run 为生产中，wait 为自动运行但没有任务，fault 含急停，idle 为停止、就绪与复位。"""

    def __init__(self, db: Recorder) -> None:
        self.db = db
        self._hour = self._hour_end = 0
        self._clear()
        self.stop: list | None = None            # [开始时间, 报警代码]
        # 首次升级到本版本时，用已有的 2 秒采样补出此前的时长
        if not db.query("SELECT 1 FROM hourly LIMIT 1"):
            db.run("INSERT OR IGNORE INTO hourly SELECT CAST(strftime('%s', strftime('%Y-%m-%d %H:00:00', ts, 'unixepoch', 'localtime'), 'utc') AS INTEGER) h,"
                   " 2.0*sum(state IN ('run','stopping')), 2.0*sum(state='wait'), 2.0*sum(state IN ('fault','estop')),"
                   " 2.0*sum(state NOT IN ('run','stopping','wait','fault','estop')), sum(power)*2.0/3600 FROM history GROUP BY h")

    def _clear(self) -> None:
        self.acc = dict.fromkeys(TIMES, 0.0)
        self.energy = 0.0

    @staticmethod
    def classify(state: str, waiting: bool) -> str:
        if state in ("run", "stopping"):
            return "wait" if waiting else "run"
        return "fault" if state in ("fault", "estop") else "idle"

    def tick(self, dt: float, now: float, kind: str, energy: float, active: dict) -> None:
        if not self._hour <= now < self._hour_end:
            self.flush(now)
            self._hour = hour_start(now)
            self._hour_end = self._hour + 3600
        self.acc[kind] += dt
        self.energy += energy
        if kind == "fault":
            if self.stop is None:
                code = next((c for c in active if DEFS[c][0] == FAULT), "")
                self.stop = [now - dt, code]
                self._save_stop(now)
        elif self.stop is not None:
            self._save_stop(now - dt)
            self.stop = None

    def _save_stop(self, end: float) -> None:
        self.db.run("INSERT INTO stops VALUES(?,?,?) ON CONFLICT(t0) DO UPDATE SET t1=excluded.t1", (self.stop[0], end, self.stop[1]))

    def flush(self, now: float) -> None:
        if self._hour and any(self.acc.values()):
            self.db.run("INSERT INTO hourly VALUES(?,?,?,?,?,?) ON CONFLICT(t) DO UPDATE SET run=run+excluded.run, wait=wait+excluded.wait,"
                        " fault=fault+excluded.fault, idle=idle+excluded.idle, energy=energy+excluded.energy",
                        (self._hour, *self.acc.values(), self.energy))
            self._clear()
        if self.stop is not None:
            self._save_stop(now)


def _buckets(now: float, by: str, count: int) -> list[float]:
    """各时段的起点，最后追加一个终点；日报按本地日历日划分。"""
    if by == "hour":
        last = hour_start(now)
        return [float(last - 3600 * k) for k in range(count - 1, -2, -1)]
    today = datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0)
    return [(today - timedelta(days=k)).timestamp() for k in range(count - 1, -2, -1)]


def _rates(r: dict) -> dict:
    planned, rnd = r["run"] + r["fault"], lambda v, n=4: None if v is None else round(v, n)
    r["total"] = r["ok"] + r["rework"] + r["scrap"]
    r["yield_"] = rnd(r["ok"] / r["total"]) if r["total"] else None
    r["takt"] = rnd(r["run"] / r["total"], 1) if r["total"] else None
    a = r["run"] / planned if planned > 1 else None
    p = min(1.0, r["ideal"] / r["run"]) if r["run"] > 30 else None
    r["a"], r["p"] = rnd(a), rnd(p)
    r["oee"] = rnd(a * p * r["yield_"]) if None not in (a, p, r["yield_"]) else None
    for k in (*TIMES, "ideal"):
        r[k] = round(r[k], 1)
    r["energy"] = round(r["energy"], 3)
    return r


def build(db: Recorder, now: float, by: str, count: int, ideal: dict[int, float]) -> dict:
    """汇总最近 count 个小时或日，含尚未结束的当前时段。ideal 为各产品的理论节拍。"""
    edges = _buckets(now, by, max(1, min(count, MAX_COUNT[by])))
    since, until = edges[0], edges[-1]
    blank = lambda: dict.fromkeys((*TIMES, *RESULTS.values(), "ideal", "energy", "stored", "shipped"), 0)
    rows = [dict(t=t, **blank()) for t in edges[:-1]]
    total = dict(t=since, **blank())

    def at(t: float) -> dict:
        lo = 0
        for i, e in enumerate(edges[:-1]):       # 时段数量少，顺序查找即可
            if e <= t:
                lo = i
        return rows[lo]

    def add(t: float, key: str, v: float) -> None:
        at(t)[key] += v
        total[key] += v

    for r in db.query("SELECT * FROM hourly WHERE t>=? AND t<?", (since, until)):
        for k in (*TIMES, "energy"):
            add(r["t"], k, r[k])
    products: dict[int, dict] = {}
    for r in db.query("SELECT min(t_out) t, product, result, count(*) n FROM parts WHERE t_out>=? AND t_out<?"
                      " GROUP BY CAST((t_out-?)/3600 AS INTEGER), product, result", (since, until, since)):
        add(r["t"], RESULTS[r["result"]], r["n"])
        add(r["t"], "ideal", r["n"] * ideal.get(r["product"], 0))
        p = products.setdefault(r["product"], dict(product=r["product"], ok=0, rework=0, scrap=0))
        p[RESULTS[r["result"]]] += r["n"]
    for r in db.query("SELECT ts, kind, qty FROM movements WHERE ts>=? AND ts<?", (since, until)):
        add(r["ts"], "stored" if r["kind"] == "in" else "shipped", r["qty"])

    reasons: dict[str, dict] = {}
    for r in db.query("SELECT * FROM stops WHERE t1>? AND t0<? ORDER BY t0", (since, until)):
        _, dev, text, _ = DEFS.get(r["code"], ("", "", "原因未记录", ""))
        x = reasons.setdefault(r["code"], dict(code=r["code"], device=dev, text=text, count=0, seconds=0.0, last=0.0))
        x["count"] += 1
        x["seconds"] += min(r["t1"], until) - max(r["t0"], since)
        x["last"] = r["t0"]
    lost = total["fault"] - sum(x["seconds"] for x in reasons.values())
    if lost > 5:                                 # 停机记录启用之前的历史数据只有时长
        x = reasons.setdefault("", dict(code="", device="", text="原因未记录", count=0, seconds=0.0, last=0.0))
        x["seconds"] += lost
    for x in reasons.values():
        x["seconds"] = round(x["seconds"], 1)
    return dict(by=by, now=now, since=since, rows=[_rates(r) for r in rows], total=_rates(total),
                products=sorted(products.values(), key=lambda x: x["product"]),
                reasons=sorted(reasons.values(), key=lambda x: -x["seconds"]))
