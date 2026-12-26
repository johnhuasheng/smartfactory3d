from .base import Station


class Cnc(Station):
    name, title = "cnc", "加工"
    steps = {0: "等待工件", 1: "工件进入", 2: "夹紧关门", 3: "切削加工", 4: "松开开门",
             5: "等待下游空闲", 6: "工件送出", 7: "自动换刀"}
    safe_steps = {0, 5}

    def __init__(self, prog) -> None:
        super().__init__(prog)
        self.part = None
        self.tool_count = 0
        self.last_cycle = 0.0
        self._t0 = 0.0
        self._seen = False
        self._load = [0, 0, 0]               # 本件切削负载：累计、采样数、最大值（0.1%）

    def conditions(self) -> list[tuple[str, bool]]:
        p, i = self.p, self.p.I
        if self.step == 0:
            return [("自动运行", p.running), ("排队位有工件", i["S2_QUEUE"] and bool(p.infeed)), ("加工位空闲", not i["S3_CNC"]),
                    ("输送机已运行", i["CV1_RUN"]), ("加工门已打开", i["CNC_OPEN"]), ("夹具已松开", i["CNC_UNCLAMPED"])]
        if self.step == 5:                   # 互锁：检测位无件且检测工站空闲才能放行
            return [("自动运行", p.running), ("检测工站空闲", p.vision.ready_for_part), ("检测位无工件", not i["S5_VISION"])]
        return []

    def logic(self) -> None:
        p, i, o, w = self.p, self.p.I, self.p.O, self.p.W
        v = p.par["cv_speed"]
        if self.step == 0:
            if not p.running:
                return
            if self.tool_count >= p.par["tool_life"]:
                o["CNC_TOOL"] = True
                self.goto(7)
            elif self.permitted():
                self.part = p.infeed.popleft()
                w["CNC_PROGRAM"] = self.part["product"]
                self._t0 = p.run_clock
                self.part["t_load"] = p.now
                o["ST1"] = True
                self.goto(1)
        elif self.step == 1:
            if self.t > 0.16 / v:            # 仅放行一件：首件越过挡停后立即复位
                o["ST1"] = False
            if i["S3_CNC"]:
                o["ST1"] = False
                o["CNC_CLAMP"] = o["CNC_DOOR"] = True
                self.goto(2)
            else:
                self.timeout(2.4 / v + 4, "E201")
        elif self.step == 2:
            if i["CNC_CLAMPED"] and i["CNC_CLOSED"]:
                o["CNC_COOLANT"] = o["CNC_START"] = True
                self.part.update(t_cut0=p.now, feed=w["CNC_FEED"], comp=w["CNC_COMP"])
                self._load = [0, 0, 0]
                self.goto(3)
            else:
                self.timeout(4, "E202")
        elif self.step == 3:
            load = p.IW["CNC_LOAD"]
            if load > 100:                   # 大于空载水平（10%）时计入切削负载
                s = self._load
                s[0], s[1], s[2] = s[0] + load, s[1] + 1, max(s[2], load)
            if i["CNC_DONE"]:
                o["CNC_START"] = o["CNC_COOLANT"] = False
                o["CNC_CLAMP"] = o["CNC_DOOR"] = False
                self.tool_count += 1
                self.part["temp"] = p.IW["CNC_TEMP"] / 10
                self.part["tool"] = self.tool_count
                total, n, top = self._load
                self.part.update(t_cut1=p.now, load_avg=round(total / n / 10, 1) if n else None, load_max=top / 10)
                self.goto(4)
            else:
                self.timeout(60, "E203")
        elif self.step == 4:
            if i["CNC_OPEN"] and i["CNC_UNCLAMPED"]:
                self.goto(5)
            else:
                self.timeout(4, "E202")
        elif self.step == 5:
            if self.permitted():
                o["ST2"] = True
                self._seen = False
                self.goto(6)
        elif self.step == 6:
            self._seen |= i["S4_CNC_OUT"]
            if self._seen and not i["S4_CNC_OUT"]:
                o["ST2"] = False
                p.vision.accept(self.part)
                self.part = None
                self.last_cycle = p.run_clock - self._t0
                self.goto(0)
            else:
                self.timeout(2.2 / v + 4, "E205")
        elif self.step == 7:
            if i["CNC_TOOL_DONE"]:
                o["CNC_TOOL"] = False
                self.tool_count = 0
                p.log("加工中心完成自动换刀")
                self.goto(0)
            else:
                self.timeout(12, "E206")

    def reset(self) -> None:
        super().reset()
        self.part = None
