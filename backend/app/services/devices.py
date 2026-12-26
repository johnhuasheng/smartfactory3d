"""设备状态汇总：由 PLC 输入输出映像与工站状态推导，用于监控列表与三维场景标识。"""
from __future__ import annotations

from ..plc.alarms import DEFS, FAULT

DEVICES = [
    ("feeder", "上料机"), ("cv1", "上料输送机"), ("cv2", "加工输送机"), ("cnc", "加工中心"), ("cv3", "检测输送机"),
    ("vision", "视觉检测站"), ("cv4", "抓取输送机"), ("robot", "六轴机器人"), ("tote", "料箱输送线"),
    ("crane", "堆垛机"), ("rack", "立体仓库"), ("outbound", "出库输送机"), ("rework", "返修箱"), ("scrap", "报废箱"), ("plc", "主控制柜"),
]
NAMES = dict(DEVICES)


def summarize(p) -> dict[str, list]:
    """返回 {设备: [状态, 状态文字]}，状态取值 run / idle / warn / fault。"""
    q, i, out = p.Q, p.I, {}
    out["feeder"] = ["run", "推料中"] if not i["FEED_RET"] else ["idle", "待机"]
    for n in ("CV1", "CV2", "CV3", "CV4"):
        out[n.lower()] = ["run", "运行"] if i[f"{n}_RUN"] else ["idle", "停止"]
    if p.cnc.step == 7 or q["CNC_TOOL"]:
        out["cnc"] = ["run", "换刀中"]
    elif i["CNC_BUSY"]:
        out["cnc"] = ["run", "加工中"] if q["CNC_ENABLE"] else ["warn", "进给保持"]
    else:
        out["cnc"] = ["run", "上下料"] if p.cnc.step in (1, 2, 4, 6) and p.active else ["idle", "待机"]
    out["vision"] = ["run", "检测中"] if p.vision.step in (2, 3) and p.active else ["idle", "待机"]
    out["robot"] = (["run", "作业中"] if q["ROB_ENABLE"] else ["warn", "任务暂停"]) if i["ROB_BUSY"] else ["idle", "待机"]
    out["tote"] = ["run", "输送中"] if i["TC1_RUN"] or i["TC2_RUN"] else ["idle", "装箱待机"]
    out["crane"] = (["run", "作业中"] if q["CRANE_ENABLE"] else ["warn", "任务暂停"]) if i["CRANE_BUSY"] else ["idle", "待机"]
    n, cap = len(p.crane.rack), p.crane.capacity
    out["rack"] = ["warn" if n >= cap else "idle", f"库存 {n}/{cap}"]
    out["outbound"] = ["run", "出库中"] if i["S9_OUT"] else ["idle", "待机"]
    out["rework"], out["scrap"] = ["idle", "可接收"], ["idle", "可接收"]
    out["plc"] = ["run", "运行"] if p.active else ["idle", "待机"]
    for a in sorted(p.alarms.active.values(), key=lambda a: DEFS[a.code][0] == FAULT):
        lvl, dev, text, _ = DEFS[a.code]
        out[dev] = ["fault" if lvl == FAULT else "warn", text]
    return out
