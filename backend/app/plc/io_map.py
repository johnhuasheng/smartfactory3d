"""PLC I/O 地址表。

这是 PLC 程序、虚拟设备、Modbus/OPC UA 驱动和监控界面共用的唯一变量表。
接入真实 PLC 时只需保证现场点位与本表一致（或修改本表地址）。

地址换算：%I b.n / %Q b.n -> Modbus 离散输入/线圈地址 b*8+n；
         %IW n / %QW n -> Modbus 输入寄存器/保持寄存器地址 n/2（16 位有符号）。
"""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Tag:
    name: str
    kind: str          # DI / DO / AI / AO
    addr: str
    desc: str
    device: str
    unit: str = ""
    scale: float = 1.0  # 工程值 = 原始值 * scale
    index: int = 0      # Modbus 地址

    def as_dict(self) -> dict:
        return asdict(self)


def _bits(kind: str, rows: dict[int, list[tuple]]) -> list[Tag]:
    out, p = [], "%I" if kind == "DI" else "%Q"
    for byte, items in rows.items():
        for bit, (name, dev, desc) in enumerate(items):
            out.append(Tag(name, kind, f"{p}{byte}.{bit}", desc, dev, index=byte * 8 + bit))
    return out


def _words(kind: str, start: int, items: list[tuple]) -> list[Tag]:
    p = "%IW" if kind == "AI" else "%QW"
    return [Tag(n, kind, f"{p}{start + 2 * i}", desc, dev, unit, scale, (start + 2 * i) // 2)
            for i, (n, dev, desc, unit, scale) in enumerate(items)]


DI = _bits("DI", {
    0: [("ESTOP_OK", "plc", "急停回路正常（常闭）"), ("DOOR_OK", "robot", "机器人安全门关闭"),
        ("AIR_OK", "plc", "气源压力开关"), ("FEED_EXT", "feeder", "推料气缸伸出到位"),
        ("FEED_RET", "feeder", "推料气缸缩回到位"), ("MAG_PRESENT", "feeder", "料仓有料"),
        ("MAG_LOW", "feeder", "料仓低料位")],
    1: [("S1_FEED", "cv1", "上料位光电"), ("S2_QUEUE", "cv1", "加工前排队位光电"),
        ("S3_CNC", "cnc", "加工位工件到位"), ("S4_CNC_OUT", "cv2", "加工出口光电"),
        ("S5_VISION", "vision", "检测位工件到位"), ("S6_PICK", "cv4", "抓取位工件到位")],
    2: [("CV1_RUN", "cv1", "上料输送机运行反馈"), ("CV2_RUN", "cv2", "加工输送机运行反馈"),
        ("CV3_RUN", "cv3", "检测输送机运行反馈"), ("CV4_RUN", "cv4", "抓取输送机运行反馈"),
        ("CV1_OL_OK", "cv1", "上料输送机热继电器正常"), ("CV2_OL_OK", "cv2", "加工输送机热继电器正常"),
        ("CV3_OL_OK", "cv3", "检测输送机热继电器正常"), ("CV4_OL_OK", "cv4", "抓取输送机热继电器正常")],
    3: [("CNC_CLOSED", "cnc", "加工门关闭到位"), ("CNC_OPEN", "cnc", "加工门打开到位"),
        ("CNC_CLAMPED", "cnc", "夹具夹紧到位"), ("CNC_UNCLAMPED", "cnc", "夹具松开到位"),
        ("CNC_BUSY", "cnc", "加工循环进行中"), ("CNC_DONE", "cnc", "加工循环完成"),
        ("CNC_TOOL_DONE", "cnc", "换刀完成")],
    4: [("CAM_READY", "vision", "相机就绪"), ("CAM_DONE", "vision", "相机测量完成")],
    5: [("ROB_READY", "robot", "机器人伺服就绪"), ("ROB_BUSY", "robot", "机器人任务执行中"),
        ("ROB_DONE", "robot", "机器人任务完成"), ("ROB_HOME", "robot", "机器人在原点"),
        ("ROB_GRIPPED", "robot", "夹爪有料检测"), ("BOX_RW_FULL", "rework", "返修箱满"),
        ("BOX_SC_FULL", "scrap", "报废箱满")],
    6: [("TOTE_DISP_DONE", "tote", "空箱下放完成"), ("TOTE_STOCK", "tote", "空箱库存有箱"),
        ("S7_TOTE_LOAD", "tote", "料箱到达装箱位"), ("S8_TOTE_IN", "tote", "料箱到达入库位"),
        ("TC1_RUN", "tote", "料箱辊道 1 运行反馈"), ("TC2_RUN", "tote", "料箱辊道 2 运行反馈")],
    7: [("CRANE_READY", "crane", "堆垛机就绪"), ("CRANE_BUSY", "crane", "堆垛机作业中"),
        ("CRANE_DONE", "crane", "堆垛机作业完成"), ("CRANE_HOME", "crane", "堆垛机在原点"),
        ("CRANE_LOADED", "crane", "载货台有箱"), ("S9_OUT", "outbound", "出库口有箱")],
})

DO = _bits("DO", {
    0: [("CV1", "cv1", "上料输送机运行"), ("CV2", "cv2", "加工输送机运行"),
        ("CV3", "cv3", "检测输送机运行"), ("CV4", "cv4", "抓取输送机运行"),
        ("TC1", "tote", "料箱辊道 1 运行"), ("TC2", "tote", "料箱辊道 2 运行"),
        ("OC", "outbound", "出库输送机运行")],
    1: [("FEED_PUSH", "feeder", "推料气缸伸出"), ("ST1", "cv1", "排队挡停放行"),
        ("ST2", "cnc", "加工位挡停放行"), ("ST3", "vision", "检测位挡停放行"),
        ("ST4", "tote", "装箱位挡停放行")],
    2: [("CNC_ENABLE", "cnc", "加工中心使能"), ("CNC_DOOR", "cnc", "加工门关闭"),
        ("CNC_CLAMP", "cnc", "夹具夹紧"), ("CNC_START", "cnc", "加工循环启动"),
        ("CNC_TOOL", "cnc", "自动换刀"), ("CNC_COOLANT", "cnc", "冷却液泵")],
    3: [("CAM_LIGHT", "vision", "检测光源"), ("CAM_TRIG", "vision", "相机触发")],
    4: [("ROB_ENABLE", "robot", "机器人伺服使能"), ("ROB_START", "robot", "机器人任务启动")],
    5: [("TOTE_DISP", "tote", "空箱下放")],
    6: [("CRANE_ENABLE", "crane", "堆垛机使能"), ("CRANE_START", "crane", "堆垛机任务启动")],
    7: [("LAMP_G", "plc", "塔灯绿"), ("LAMP_Y", "plc", "塔灯黄"), ("LAMP_R", "plc", "塔灯红"),
        ("BUZZER", "plc", "蜂鸣器"), ("DRIVE_PWR", "plc", "驱动主接触器")],
})

AI = _words("AI", 100, [
    ("AIR_KPA", "plc", "气源压力", "kPa", 1), ("CNC_RPM", "cnc", "主轴转速", "rpm", 1),
    ("CNC_LOAD", "cnc", "主轴负载", "%", 0.1), ("CNC_TEMP", "cnc", "主轴温度", "℃", 0.1),
    ("CAM_DEV", "vision", "尺寸偏差测量值", "µm", 0.1), ("MAG_COUNT", "feeder", "料仓数量", "件", 1),
    ("TOTE_COUNT", "tote", "空箱数量", "箱", 1),
    ("CV1_AMP", "cv1", "上料输送机电流", "A", 0.01), ("CV2_AMP", "cv2", "加工输送机电流", "A", 0.01),
    ("CV3_AMP", "cv3", "检测输送机电流", "A", 0.01), ("CV4_AMP", "cv4", "抓取输送机电流", "A", 0.01),
    ("ROB_J1", "robot", "机器人 J1 角度", "°", 0.1), ("ROB_J2", "robot", "机器人 J2 角度", "°", 0.1),
    ("ROB_J3", "robot", "机器人 J3 角度", "°", 0.1), ("ROB_J4", "robot", "机器人 J4 角度", "°", 0.1),
    ("ROB_J5", "robot", "机器人 J5 角度", "°", 0.1), ("ROB_J6", "robot", "机器人 J6 角度", "°", 0.1),
    ("CRANE_X", "crane", "堆垛机行走位置", "m", 0.001), ("CRANE_Y", "crane", "堆垛机升降位置", "m", 0.001),
    ("CRANE_F", "crane", "货叉位置", "m", 0.001), ("POWER_KW", "plc", "产线总功率", "kW", 0.01),
])

AO = _words("AO", 100, [
    ("CV_SPEED", "cv1", "输送速度给定", "m/s", 0.001), ("CNC_PROGRAM", "cnc", "加工程序号", "", 1),
    ("CNC_FEED", "cnc", "进给倍率", "%", 1), ("CNC_COMP", "cnc", "刀具补偿", "µm", 1),
    ("ROB_JOB", "robot", "机器人任务号", "", 1), ("ROB_SLOT", "robot", "装箱槽位号", "", 1),
    ("ROB_SPEED", "robot", "机器人速度倍率", "%", 1), ("ROB_JOG_AXIS", "robot", "点动轴（符号为方向）", "", 1),
    ("CRANE_TASK", "crane", "堆垛机任务号", "", 1), ("CRANE_COL", "crane", "目标列", "", 1),
    ("CRANE_LEVEL", "crane", "目标层", "", 1),
])

ALL = DI + DO + AI + AO
BY_NAME = {f"{t.kind}:{t.name}": t for t in ALL}


def zero_inputs() -> tuple[dict, dict]:
    return {t.name: False for t in DI}, {t.name: 0 for t in AI}


def zero_outputs() -> tuple[dict, dict]:
    return {t.name: False for t in DO}, {t.name: 0 for t in AO}
