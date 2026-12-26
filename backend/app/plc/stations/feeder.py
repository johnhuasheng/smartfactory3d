from .base import Station


class Feeder(Station):
    name, title = "feeder", "上料"
    steps = {0: "等待上料条件", 1: "推料伸出", 2: "推料缩回", 3: "上料间隔"}

    def conditions(self) -> list[tuple[str, bool]]:
        if self.step:
            return []
        p, i = self.p, self.p.I
        return [("自动运行", p.running), ("任务需要投料", p.order_needs_blank()), ("料仓有料", i["MAG_PRESENT"]), ("推料气缸已缩回", i["FEED_RET"]),
                ("上料位空闲", not i["S1_FEED"]), ("排队件数未达上限", len(p.infeed) < p.par["queue_limit"])]

    def logic(self) -> None:
        p, i, o = self.p, self.p.I, self.p.O
        if self.step == 0:
            if self.permitted():
                o["FEED_PUSH"] = True
                self.goto(1)
        elif self.step == 1:
            if i["FEED_EXT"]:
                o["FEED_PUSH"] = False
                p.infeed.append(p.new_record())
                self.goto(2)
            else:
                self.timeout(4, "E111")
        elif self.step == 2:
            if i["FEED_RET"]:
                self.goto(3)
            else:
                self.timeout(4, "E111")
        elif self.t >= p.par["feed_gap"]:
            self.goto(0)
