from .base import Station


class ToteLine(Station):
    name, title = "tote", "料箱"
    steps = {0: "等待空箱", 1: "下放空箱", 2: "送至装箱位", 3: "装箱中", 4: "等待入库位空闲", 5: "送往入库位", 6: "离开装箱位"}
    safe_steps = {0, 3, 4}

    def __init__(self, prog) -> None:
        super().__init__(prog)
        self.items: list[dict] = []
        self.order_id = None
        self.inbound: dict | None = None     # 已到入库位、等待堆垛机的料箱

    @property
    def next_slot(self) -> int:
        return len(self.items)

    def can_load(self, part: dict) -> bool:
        return (self.step == 3 and self.p.I["S7_TOTE_LOAD"] and len(self.items) < self.p.par["tote_qty"]
                and self.order_id in (None, part["order"]))

    def loaded(self, part: dict) -> None:
        self.order_id = part["order"]
        self.items.append(part)

    def conditions(self) -> list[tuple[str, bool]]:
        p, i = self.p, self.p.I
        if self.step == 0:
            return [("自动运行", p.running), ("有空箱库存", i["TOTE_STOCK"]), ("下放机构已复位", not i["TOTE_DISP_DONE"]), ("装箱位无箱", not i["S7_TOTE_LOAD"])]
        if self.step == 3:                   # 满箱或订单尾箱时发出
            return [("箱内有工件", bool(self.items)), ("已装满或任务已完成", len(self.items) >= p.par["tote_qty"] or p.order_finished(self.order_id))]
        if self.step == 4:                   # 互锁：入库位空且机器人不在放置动作
            return [("自动运行", p.running), ("入库位无箱", self.inbound is None and not i["S8_TOTE_IN"]), ("机器人不在放件", p.robot.step != 4)]
        return []

    def logic(self) -> None:
        p, i, o = self.p, self.p.I, self.p.O
        if self.step == 0:
            if self.permitted():
                o["TOTE_DISP"] = True
                self.goto(1)
        elif self.step == 1:
            if i["TOTE_DISP_DONE"]:
                o["TOTE_DISP"] = False
                o["TC1"] = True
                self.goto(2)
            else:
                self.timeout(6, "E501")
        elif self.step == 2:
            if i["S7_TOTE_LOAD"]:
                o["TC1"] = False
                self.goto(3)
            else:
                self.timeout(14, "E502")
        elif self.step == 3:
            if self.permitted():
                self.goto(4)
        elif self.step == 4:
            if self.permitted():
                o["ST4"] = o["TC1"] = o["TC2"] = True
                self.goto(6)
        elif self.step == 6:
            if not i["S7_TOTE_LOAD"] and self.t > 1.5:
                o["ST4"] = False
                self.goto(5)
            else:
                self.timeout(8, "E502")
        elif self.step == 5:
            if i["S8_TOTE_IN"]:
                o["TC1"] = o["TC2"] = False
                self.inbound = dict(order=self.order_id, product=self.items[0]["product"],
                                    qty=len(self.items), sns=[x["sn"] for x in self.items])
                self.items, self.order_id = [], None
                self.goto(0)
            else:
                self.timeout(20, "E502")

    def reset(self) -> None:
        super().reset()
        self.items, self.order_id, self.inbound = [], None, None
