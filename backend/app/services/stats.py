"""生产统计：全部指标由 PLC 事件与运行时钟累计得到。"""
from __future__ import annotations

from collections import deque


class Stats:
    KEEP = ("ok", "rework", "scrap", "stored", "shipped", "run_time", "fault_time", "idle_time", "energy", "ideal_time")

    def __init__(self) -> None:
        self.reset(0.0)

    def reset(self, now: float) -> None:
        self.since = now
        self.ok = self.rework = self.scrap = self.stored = self.shipped = 0
        self.run_time = self.fault_time = self.idle_time = self.energy = 0.0
        self.ideal_time = 0.0
        self.clock = 0.0                                 # 生产时钟：不含停机，也不含没有任务的空等
        self.waited = False
        self.finish: deque[float] = deque(maxlen=21)     # 完成检测时的生产时钟
        self.recent: deque[bool] = deque(maxlen=50)

    @property
    def total(self) -> int:
        return self.ok + self.rework + self.scrap

    def tick(self, dt: float, kind: str, energy_delta: float) -> None:
        """kind 见 report.Ledger：生产、无任务等待、故障、待机。等待任务与待机同属计划停机。"""
        if kind == "run":
            self.run_time += dt
            self.clock += dt
        elif kind == "fault":
            self.fault_time += dt
        else:
            self.idle_time += dt
            self.waited = self.waited or kind == "wait"
        self.energy += energy_delta

    def on_inspected(self, result: str, ideal: float) -> None:
        if result == "OK":
            self.ok += 1
        elif result == "RW":
            self.rework += 1
        else:
            self.scrap += 1
        if self.waited:         # 空等后重新投料，首件间隔含整线填充时间，不作为节拍
            self.waited = False
            self.finish.clear()
        self.finish.append(self.clock)
        self.recent.append(result == "OK")
        self.ideal_time += ideal

    @property
    def takt(self) -> float | None:
        """平均节拍（秒/件）：最近 20 件的完成间隔平均值，仅计生产时间。"""
        f = self.finish
        return (f[-1] - f[0]) / (len(f) - 1) if len(f) > 1 else None

    @property
    def takt_last(self) -> float | None:
        return self.finish[-1] - self.finish[-2] if len(self.finish) > 1 else None

    @property
    def yield_rate(self) -> float | None:
        return self.ok / self.total if self.total else None

    @property
    def yield_recent(self) -> float | None:
        return sum(self.recent) / len(self.recent) if self.recent else None

    def oee(self) -> dict:
        planned = self.run_time + self.fault_time          # 计划停机（待机、无任务）不计入
        a = self.run_time / planned if planned > 1 else None
        p = min(1.0, self.ideal_time / self.run_time) if self.run_time > 30 else None
        q = self.yield_rate
        return dict(a=a, p=p, q=q, oee=a * p * q if None not in (a, p, q) else None)

    def snapshot(self) -> dict:
        r = lambda v, n=4: None if v is None else round(v, n)
        o = {k: r(v) for k, v in self.oee().items()}
        t = self.takt
        return dict(total=self.total, ok=self.ok, rework=self.rework, scrap=self.scrap, stored=self.stored,
                    shipped=self.shipped, yield_=r(self.yield_rate), yield_recent=r(self.yield_recent), takt=r(t, 2),
                    takt_last=r(self.takt_last, 2), uph=r(3600 / t, 1) if t else None, oee=o, run_time=r(self.run_time, 1),
                    fault_time=r(self.fault_time, 1), idle_time=r(self.idle_time, 1), energy=r(self.energy, 3), since=self.since)

    def dump(self) -> dict:
        return {k: getattr(self, k) for k in self.KEEP} | dict(since=self.since, recent=list(self.recent))

    def restore(self, d: dict) -> None:
        for k in self.KEEP:
            setattr(self, k, d.get(k, 0))
        self.since = d.get("since", self.since)
        self.recent.extend(d.get("recent", []))
