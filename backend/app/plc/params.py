"""工艺参数定义。修改后在下一个扫描周期生效，并保存到数据库。"""
from __future__ import annotations

# 名称: (分组, 标签, 默认值, 最小, 最大, 步长, 单位, 说明)
DEFS: dict[str, tuple] = {
    "cv_speed": ("输送线", "输送速度", 0.50, 0.15, 0.80, 0.05, "m/s", "四段主输送机的速度给定"),
    "feed_gap": ("输送线", "上料间隔", 1.0, 0.2, 10.0, 0.2, "s", "两次推料之间的最小延时"),
    "queue_limit": ("输送线", "排队上限", 4, 1, 8, 1, "件", "上料输送机上允许的在制品数量"),
    "feed_override": ("加工中心", "进给倍率", 100, 50, 140, 5, "%", "提高可缩短节拍，但切削力和让刀变形增大"),
    "tool_comp": ("加工中心", "刀具补偿", 0, -60, 60, 1, "µm", "直接叠加到成品尺寸偏差"),
    "cold_comp": ("加工中心", "冷机热补偿", 1, 0, 1, 1, "", "投入：主轴低于 38 ℃ 时按温度自动修正刀补，避免停机后重新开工时尺寸偏大"),
    "wear_comp": ("加工中心", "刀具磨损补偿", 1, 0, 1, 1, "", "投入：按当前刀具已加工件数自动修正刀补，抵消磨损引起的尺寸逐件偏大"),
    "tool_life": ("加工中心", "刀具寿命", 40, 5, 200, 5, "件", "达到件数后自动换刀，关闭磨损补偿时，过长会造成后期连续超差"),
    "temp_warn": ("加工中心", "主轴温度预警", 62, 45, 90, 1, "℃", "超过后产生警告"),
    "temp_trip": ("加工中心", "主轴温度停机", 75, 50, 110, 1, "℃", "超过后停机"),
    "tol_upper": ("视觉检测", "上偏差", 20, 5, 100, 1, "µm", "大于上偏差判为返修（余量未切净）"),
    "tol_lower": ("视觉检测", "下偏差", -20, -100, -5, 1, "µm", "小于下偏差判为报废（过切）"),
    "settle_time": ("视觉检测", "拍照稳定时间", 0.3, 0.1, 2.0, 0.1, "s", "工件停稳到触发相机的延时"),
    "ng_limit": ("视觉检测", "连续不合格停机数", 4, 1, 20, 1, "件", "连续不合格达到该值时停机"),
    "robot_speed": ("机器人", "速度倍率", 80, 20, 100, 5, "%", "机器人全局运行速度"),
    "grip_retry": ("机器人", "抓取重试次数", 1, 0, 5, 1, "次", "有料检测失败后的重试次数"),
    "tote_qty": ("仓储", "每箱数量", 4, 1, 4, 1, "件", "料箱装满该数量后入库"),
    "auto_supply": ("仓储", "物流补给", 1, 0, 1, 1, "", "自动：缺料或满箱约 45 秒后由物流补给；人工：手动处理"),
    "store_mode": ("仓储", "入库策略", 0, 0, 1, 1, "", "新料箱选择库位的规则"),
    "auto_ship": ("仓储", "自动出库阈值", 80, 10, 100, 5, "%", "库位占用率达到后按先进先出自动出库；100 为关闭"),
}


def defaults() -> dict:
    return {k: v[2] for k, v in DEFS.items()}


def describe(values: dict) -> list[dict]:
    keys = ("group", "label", "default", "min", "max", "step", "unit", "desc")
    return [dict(zip(keys, d), key=k, value=values[k]) for k, d in DEFS.items()]


def validate(key: str, value: float, current: dict) -> float:
    if key not in DEFS:
        raise ValueError(f"未知参数：{key}")
    _, label, default, lo, hi, *_ = DEFS[key]
    value = float(value)
    if not lo <= value <= hi:
        raise ValueError(f"{label}应在 {lo} 到 {hi} 之间")
    if key == "temp_trip" and value <= current["temp_warn"]:
        raise ValueError("停机温度必须高于预警温度")
    if key == "temp_warn" and value >= current["temp_trip"]:
        raise ValueError("预警温度必须低于停机温度")
    return int(round(value)) if isinstance(default, int) else round(value, 3)
