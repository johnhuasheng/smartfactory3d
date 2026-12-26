"""报警定义与报警管理。FAULT 级别会使产线停机，WARN 级别仅提示。"""
from __future__ import annotations

from dataclasses import dataclass

FAULT, WARN = "fault", "warn"

DEFS: dict[str, tuple[str, str, str, str]] = {
    # 代码: (级别, 设备, 内容, 处理建议)
    "E001": (FAULT, "plc", "急停按钮已按下", "确认现场安全，释放急停按钮后复位"),
    "E002": (FAULT, "robot", "机器人安全门打开", "关闭安全门后复位"),
    "E003": (FAULT, "plc", "气源压力过低", "检查空压机与管路泄漏"),
    "E004": (FAULT, "plc", "PLC 扫描异常", "查看操作日志中的异常信息，复位后重试"),
    "E101": (FAULT, "cv1", "上料输送机过载跳闸", "清除卡滞，等待热继电器冷却后复位"),
    "E102": (FAULT, "cv2", "加工输送机过载跳闸", "清除卡滞，等待热继电器冷却后复位"),
    "E103": (FAULT, "cv3", "检测输送机过载跳闸", "清除卡滞，等待热继电器冷却后复位"),
    "E104": (FAULT, "cv4", "抓取输送机过载跳闸", "清除卡滞，等待热继电器冷却后复位"),
    "E111": (FAULT, "feeder", "推料气缸动作超时", "检查气缸、磁性开关与气源"),
    "E201": (FAULT, "cnc", "工件到达加工位超时", "检查加工位光电传感器与输送机"),
    "E202": (FAULT, "cnc", "夹具或加工门动作超时", "检查夹具气缸与到位开关"),
    "E203": (FAULT, "cnc", "加工循环超时", "检查加工中心状态"),
    "E204": (FAULT, "cnc", "主轴温度超过停机限值", "检查冷却系统，待温度下降后复位"),
    "E205": (FAULT, "cnc", "工件离开加工位超时", "检查挡停气缸与输送机"),
    "E206": (FAULT, "cnc", "自动换刀超时", "检查刀库"),
    "E301": (FAULT, "vision", "工件到达检测位超时", "检查检测位光电传感器与输送机"),
    "E302": (FAULT, "vision", "视觉测量超时", "检查相机供电与通讯"),
    "E303": (FAULT, "vision", "连续不合格数达到限值", "检查刀具状态与尺寸补偿"),
    "E304": (FAULT, "vision", "工件离开检测位超时", "检查挡停气缸与输送机"),
    "E401": (FAULT, "robot", "机器人伺服未就绪", "检查机器人控制柜报警"),
    "E402": (FAULT, "robot", "机器人抓取失败", "检查夹爪气路与抓取位工件"),
    "E403": (FAULT, "robot", "机器人任务超时", "检查机器人控制柜"),
    "E404": (FAULT, "robot", "工件到达抓取位超时", "检查抓取位光电传感器与输送机"),
    "E501": (FAULT, "tote", "空箱下放超时", "检查空箱供给机构"),
    "E502": (FAULT, "tote", "料箱输送超时", "检查料箱辊道与光电传感器"),
    "E601": (FAULT, "crane", "堆垛机未就绪", "检查堆垛机变频器"),
    "E602": (FAULT, "crane", "堆垛机作业超时", "检查货叉与定位"),
    "W101": (WARN, "feeder", "料仓低料位", "补充坯料"),
    "W102": (WARN, "feeder", "料仓已空，等待补料", "补充坯料"),
    "W201": (WARN, "cnc", "主轴温度偏高", "检查冷却系统或降低进给倍率"),
    "W202": (WARN, "cnc", "刀具寿命即将用尽", "到达寿命后将自动换刀"),
    "W401": (WARN, "rework", "返修箱已满", "清空返修箱"),
    "W402": (WARN, "scrap", "报废箱已满", "清空报废箱"),
    "W501": (WARN, "tote", "空箱库存不足", "补充空料箱"),
    "W601": (WARN, "crane", "立体仓库已满", "执行出库"),
    "W701": (WARN, "plc", "有设备保养到期", "停机后按“设备保养”页的内容保养并登记"),
}


@dataclass
class ActiveAlarm:
    code: str
    raised: float
    acked: bool = False
    cond: bool = True

    def as_dict(self) -> dict:
        lvl, dev, text, hint = DEFS[self.code]
        return dict(code=self.code, level=lvl, device=dev, text=text, hint=hint,
                    raised=self.raised, acked=self.acked, cond=self.cond)


class AlarmManager:
    def __init__(self) -> None:
        self.active: dict[str, ActiveAlarm] = {}
        self.events: list[tuple] = []        # (raise|clear|ack, code, time)

    def set(self, code: str, cond: bool, now: float) -> None:
        a = self.active.get(code)
        if cond and a is None:
            self.active[code] = ActiveAlarm(code, now)
            self.events.append(("raise", code, now))
        elif a is not None:
            a.cond = cond
            if not cond and DEFS[code][0] == WARN:
                self._clear(code, now)

    def _clear(self, code: str, now: float) -> None:
        del self.active[code]
        self.events.append(("clear", code, now))

    def reset(self, now: float) -> list[str]:
        """复位：清除条件已消失的故障，返回仍存在的故障代码。"""
        for code in [c for c, a in self.active.items() if DEFS[c][0] == FAULT and not a.cond]:
            self._clear(code, now)
        return [c for c in self.active if DEFS[c][0] == FAULT]

    def ack(self, code: str | None, now: float) -> int:
        n = 0
        for a in self.active.values():
            if not a.acked and code in (None, a.code):
                a.acked = True
                n += 1
                self.events.append(("ack", a.code, now))
        return n

    @property
    def has_fault(self) -> bool:
        return any(DEFS[c][0] == FAULT for c in self.active)

    @property
    def has_warn(self) -> bool:
        return any(DEFS[c][0] == WARN for c in self.active)

    def list(self) -> list[dict]:
        return [a.as_dict() for a in sorted(self.active.values(), key=lambda a: -a.raised)]
