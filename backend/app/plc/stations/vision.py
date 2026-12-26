from .base import Station

OK, REWORK, SCRAP = "OK", "RW", "SC"


class Vision(Station):
    name, title = "vision", "检测"
    steps = {0: "等待工件", 1: "工件到位中", 2: "停稳延时", 3: "拍照测量", 4: "等待抓取位空闲", 5: "工件送出"}
    safe_steps = {0, 4}

    def __init__(self, prog) -> None:
        super().__init__(prog)
        self.part = None
        self.ng_run = 0

    @property
    def ready_for_part(self) -> bool:
        return self.step == 0 and self.part is None

    def accept(self, part: dict) -> None:
        self.part = part
        self.goto(1)

    def judge(self, dev: float) -> str:
        if dev > self.p.par["tol_upper"]:
            return REWORK
        if dev < self.p.par["tol_lower"]:
            return SCRAP
        return OK

    def conditions(self) -> list[tuple[str, bool]]:
        if self.step != 4:
            return []
        p = self.p
        return [("自动运行", p.running), ("抓取工站空闲", p.robot.ready_for_part), ("抓取位无工件", not p.I["S6_PICK"])]

    def logic(self) -> None:
        p, i, o = self.p, self.p.I, self.p.O
        v = p.par["cv_speed"]
        if self.step == 1:
            if i["S5_VISION"]:
                o["CAM_LIGHT"] = True
                self.goto(2)
            else:
                self.timeout(2.6 / v + 4, "E301")
        elif self.step == 2:
            if self.t >= p.par["settle_time"] and i["CAM_READY"] and not i["CAM_DONE"]:
                o["CAM_TRIG"] = True
                self.goto(3)
            else:
                self.timeout(3, "E302")
        elif self.step == 3:
            if i["CAM_DONE"]:
                self.part["dev"] = p.IW["CAM_DEV"] / 10
                self.part["result"] = self.judge(self.part["dev"])
                o["CAM_TRIG"] = o["CAM_LIGHT"] = False
                p.on_inspected(self.part)
                self.goto(4)
                self.ng_run = 0 if self.part["result"] == OK else self.ng_run + 1
                if self.ng_run >= p.par["ng_limit"]:
                    self.ng_run = 0
                    p.trip("E303")
            else:
                self.timeout(3, "E302")
        elif self.step == 4:
            if self.permitted():
                o["ST3"] = True
                self.goto(5)
        elif self.step == 5:                 # 工件完全离开检测位后关闭挡停
            if not i["S5_VISION"] and self.t > 0.2 / v:
                o["ST3"] = False
                p.robot.accept(self.part)
                self.part = None
                self.goto(0)
            else:
                self.timeout(1.0 / v + 4, "E304")

    def reset(self) -> None:
        super().reset()
        self.part, self.ng_run = None, 0
