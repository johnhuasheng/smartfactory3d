from .base import Station

JOB = {"RW": 3, "SC": 4}


class RobotStation(Station):
    name, title = "robot", "抓取分拣"
    steps = {0: "等待工件", 1: "工件到位中", 2: "等待分拣目标", 3: "抓取工件", 4: "放置工件", 5: "任务握手复位"}
    safe_steps = {0, 2}

    def __init__(self, prog) -> None:
        super().__init__(prog)
        self.part = None
        self.retry = 0
        self.dest = 0
        self._next = 0

    @property
    def ready_for_part(self) -> bool:
        return self.step == 0 and self.part is None

    def accept(self, part: dict) -> None:
        self.part = part
        self.goto(1)

    def _start(self, job: int, slot: int, step: int) -> None:
        self.p.W["ROB_JOB"], self.p.W["ROB_SLOT"] = job, slot
        self.p.O["ROB_START"] = True
        self.goto(step)

    def conditions(self) -> list[tuple[str, bool]]:
        """互锁：分拣目标具备接收条件才允许抓取。"""
        if self.step != 2:
            return []
        p, i, r = self.p, self.p.I, self.part["result"]
        target = (("料箱可装入本任务工件", p.tote.can_load(self.part)) if r == "OK"
                  else ("返修箱未满", not i["BOX_RW_FULL"]) if r == "RW" else ("报废箱未满", not i["BOX_SC_FULL"]))
        return [("自动运行", p.running), ("机器人任务握手已复位", not i["ROB_DONE"]), ("机器人空闲", not i["ROB_BUSY"]), target]

    def logic(self) -> None:
        p, i, o = self.p, self.p.I, self.p.O
        limit = 14 / (p.par["robot_speed"] / 100)
        if self.step == 1:
            if i["S6_PICK"]:
                self.goto(2)
            else:
                self.timeout(4.5 / p.par["cv_speed"] + 4, "E404")
        elif self.step == 2:
            if self.permitted():
                self._start(1, 0, 3)
        elif self.step == 3:
            if i["ROB_DONE"]:
                o["ROB_START"] = False
                if i["ROB_GRIPPED"]:
                    self.part.update(t_pick=p.now, retry=self.retry)
                    self.retry, self._next = 0, 4
                elif self.retry < p.par["grip_retry"]:
                    self.retry += 1
                    p.log(f"抓取失败，第 {self.retry} 次重试")
                    self._next = 2
                else:
                    self.retry, self._next = 0, 2
                    p.trip("E402")
                self.goto(5)
            else:
                self.timeout(limit, "E403")
        elif self.step == 5:
            if not i["ROB_DONE"]:
                if self._next == 4:
                    r = self.part["result"]
                    self._start(2 if r == "OK" else JOB[r], p.tote.next_slot, 4)
                else:
                    self.goto(self._next)
        elif self.step == 4:
            if i["ROB_DONE"] and not i["ROB_GRIPPED"]:
                o["ROB_START"] = False
                self.part["t_place"] = p.now
                if self.part["result"] == "OK":
                    p.tote.loaded(self.part)
                    self.part["slot"] = p.tote.next_slot
                p.on_sorted(self.part)
                self.part = None
                self._next = 0
                self.goto(5)
            else:
                self.timeout(limit, "E403")

    def reset(self) -> None:
        super().reset()
        self.part, self.retry, self._next = None, 0, 0
