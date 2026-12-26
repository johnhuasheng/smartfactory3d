from ...plant import layout as L
from .base import Station


class CraneStation(Station):
    name, title = "crane", "仓储"
    steps = {0: "等待任务", 1: "入库作业", 2: "出库作业", 3: "任务握手复位"}

    def __init__(self, prog) -> None:
        super().__init__(prog)
        self.rack: dict[tuple[int, int], dict] = {}     # 库存台账（保持型数据）
        self.requests: list[tuple[int, int]] = []       # 人工出库请求
        self.job: dict | None = None
        self.slot = (0, 0)

    @property
    def capacity(self) -> int:
        return L.RACK_COLS * L.RACK_LEVELS

    def _free_slot(self) -> tuple[int, int] | None:
        free = [(c, l) for c in range(1, L.RACK_COLS + 1) for l in range(1, L.RACK_LEVELS + 1) if (c, l) not in self.rack]
        if not free:
            return None
        if self.p.par["store_mode"] == 1:
            return min(free, key=lambda s: (s[1], s[0]))
        # 行走与升降同步运动，行程时间取两者较大值
        return min(free, key=lambda s: (max((s[0] - 1) * L.RACK_PITCH_X / 2.2, (s[1] - 1) * L.RACK_PITCH_Y / 0.9), s[1], s[0]))

    def _pick_outbound(self) -> tuple[int, int] | None:
        while self.requests:
            s = self.requests.pop(0)
            if s in self.rack:
                return s
        if self._auto_ship():
            return min(self.rack, key=lambda s: self.rack[s]["time"])      # 先进先出
        return None

    def _start(self, task: int, slot: tuple[int, int], step: int) -> None:
        self.slot = slot
        w = self.p.W
        w["CRANE_TASK"], w["CRANE_COL"], w["CRANE_LEVEL"] = task, *slot
        self.p.O["CRANE_START"] = True
        self.goto(step)

    def conditions(self) -> list[tuple[str, bool]]:
        if self.step:
            return []
        p, i = self.p, self.p.I
        store = p.tote.inbound is not None and i["S8_TOTE_IN"]
        ship = not i["S9_OUT"] and (bool(self.requests) or self._auto_ship())
        return [("自动运行", p.running), ("堆垛机空闲且握手已复位", not i["CRANE_DONE"] and not i["CRANE_BUSY"]),
                ("有料箱待入库或出库", store or ship), ("入库时有空货位", not store or ship or len(self.rack) < self.capacity)]

    def _auto_ship(self) -> bool:
        limit = self.p.par["auto_ship"]
        return limit < 100 and len(self.rack) >= self.capacity * limit / 100

    def logic(self) -> None:
        p, i, o = self.p, self.p.I, self.p.O
        o["OC"] = p.running or i["S9_OUT"]
        if self.step == 0:
            if not self.permitted():
                return
            if p.tote.inbound and i["S8_TOTE_IN"]:
                slot = self._free_slot()
                if slot:
                    self.job = p.tote.inbound
                    self._start(1, slot, 1)
                    return
            if not i["S9_OUT"]:
                slot = self._pick_outbound()
                if slot:
                    self.job = self.rack[slot]
                    self._start(2, slot, 2)
        elif self.step == 1:
            if p.tote.inbound is self.job and i["CRANE_LOADED"]:
                p.tote.inbound = None                      # 取箱后入库位释放
            if i["CRANE_DONE"]:
                o["CRANE_START"] = False
                self.rack[self.slot] = {**self.job, "time": p.now}
                p.on_stored(self.slot, self.job)
                self.job = None
                self.goto(3)
            else:
                self.timeout(60, "E602")
        elif self.step == 2:
            if i["CRANE_DONE"]:
                o["CRANE_START"] = False
                self.rack.pop(self.slot, None)
                p.on_shipped(self.slot, self.job)
                self.job = None
                self.goto(3)
            else:
                self.timeout(60, "E602")
        elif not i["CRANE_DONE"]:
            self.goto(0)

    def reset(self) -> None:
        super().reset()
        self.job = None
        self.requests.clear()
