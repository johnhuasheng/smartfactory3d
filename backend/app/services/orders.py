"""生产任务管理：订单排队、下达与完成（MES 层）。所有方法都在扫描线程内调用。"""
from __future__ import annotations

from ..plant.machine import PROGRAMS

WAIT, ACTIVE, PAUSED, DONE, CANCELLED = "waiting", "active", "paused", "done", "cancelled"


class OrderError(ValueError):
    pass


class OrderManager:
    def __init__(self, prog, save) -> None:
        self.p, self.save = prog, save
        self.orders: dict[int, dict] = {}

    def load(self, rows: list[dict]) -> None:
        for r in rows:
            self.orders[r["id"]] = r
            if r["status"] in (DONE, CANCELLED):
                self.p.finished_orders.add(r["id"])
            if r["status"] == ACTIVE:
                # 重启后在制品已不存在，按合格与不合格数恢复投料进度
                r["released"] = r["good"] + r["rework"] + r["scrap"]
                self.p.order = r

    def seed(self) -> None:
        for product, qty in ((1, 24), (2, 16), (3, 20)):
            self.create(product, qty, 5)

    def _get(self, oid: int) -> dict:
        if oid not in self.orders:
            raise OrderError("任务不存在")
        return self.orders[oid]

    def create(self, product: int, qty: int, priority: int = 5, note: str = "") -> dict:
        if product not in PROGRAMS:
            raise OrderError("产品型号不存在")
        if not 1 <= qty <= 999:
            raise OrderError("计划数量应在 1 到 999 之间")
        if not 1 <= priority <= 9:
            raise OrderError("优先级应在 1 到 9 之间")
        oid = max(self.orders, default=0) + 1
        o = dict(id=oid, no=f"WO-{oid:05d}", product=product, qty=qty, priority=priority, note=note[:60], status=WAIT,
                 closing=0, released=0, good=0, rework=0, scrap=0, created=self.p.now, started=None, finished=None)
        self.orders[oid] = o
        self.save(o)
        return o

    def pause(self, oid: int) -> tuple[bool, str]:
        o = self._get(oid)
        if o["status"] == WAIT:
            o["status"] = PAUSED
        elif o["status"] == PAUSED:
            o["status"] = WAIT
        else:
            raise OrderError("只有排队中的任务可以挂起或恢复")
        self.save(o)
        return True, f"{o['no']} 已{'挂起' if o['status'] == PAUSED else '恢复排队'}"

    def set_priority(self, oid: int, priority: int) -> tuple[bool, str]:
        o = self._get(oid)
        if o["status"] not in (WAIT, PAUSED):
            raise OrderError("只有未开始的任务可以调整优先级")
        if not 1 <= priority <= 9:
            raise OrderError("优先级应在 1 到 9 之间")
        o["priority"] = priority
        self.save(o)
        return True, f"{o['no']} 优先级已改为 {priority}"

    def cancel(self, oid: int) -> tuple[bool, str]:
        o = self._get(oid)
        if o["status"] in (DONE, CANCELLED):
            raise OrderError("任务已结束")
        if o["status"] == ACTIVE:
            if self.p.wip:
                o["closing"] = 1            # 停止投料，在制品继续流转至完成
                self.save(o)
                return True, f"{o['no']} 已停止投料，在制品完成后结单"
            self._finish(o, DONE if o["good"] else CANCELLED)
            return True, f"{o['no']} 已结单"
        o["status"], o["finished"] = CANCELLED, self.p.now
        self.save(o)
        return True, f"{o['no']} 已取消"

    def _finish(self, o: dict, status: str) -> None:
        o["status"], o["finished"] = status, self.p.now
        self.p.finished_orders.add(o["id"])
        self.p.order = None
        self.save(o)
        self.p.log(f"生产任务 {o['no']} {'完成' if status == DONE else '取消'}，合格 {o['good']} 件")

    def tick(self) -> None:
        o = self.p.order
        if o and o["good"] >= o["qty"] and not self.p.wip:
            self._finish(o, DONE)
            o = None
        if o and o["closing"] and not self.p.wip:      # 提前结单
            self._finish(o, DONE if o["good"] else CANCELLED)
            o = None
        if o is None and self.p.running and not self.p.wip:
            queue = [x for x in self.orders.values() if x["status"] == WAIT]
            if queue:
                n = min(queue, key=lambda x: (x["priority"], x["id"]))
                n["status"], n["started"] = ACTIVE, self.p.now
                self.p.order = n
                self.save(n)
                self.p.log(f"下达生产任务 {n['no']}：{PROGRAMS[n['product']]['name']} × {n['qty']}")

    def list(self) -> list[dict]:
        rank = {ACTIVE: 0, WAIT: 1, PAUSED: 2, DONE: 3, CANCELLED: 3}
        rows = sorted(self.orders.values(), key=lambda x: (rank[x["status"]], x["priority"] if rank[x["status"]] < 3 else -(x["finished"] or 0), x["id"]))
        return rows[:60]
