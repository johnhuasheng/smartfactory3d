"""设备保养：按实际运行小时、动作次数和行走里程累计用量，到期提醒，并保存完成记录。

用量只由 PLC 输入映像的到位、完成、运行反馈信号推导，接入真实 PLC 后同样有效。
"""
from __future__ import annotations

from .devices import NAMES
from .recorder import Recorder

RATE_MIN = 600.0           # 累计生产满 10 分钟后才推算剩余时间（秒）
RATE_KEEP = 8 * 3600.0     # 用量速率的平均时间窗（生产时间，秒）
# 编号: (设备, 保养内容, 计量依据, 单位, 默认周期, 信号类型, 信号)
ITEMS: dict[str, tuple] = {
    "belt1": ("cv1", "皮带张紧，轴承加注润滑脂", "电机运行时间", "h", 500, "time", "CV1_RUN"),
    "belt2": ("cv2", "皮带张紧，轴承加注润滑脂", "电机运行时间", "h", 500, "time", "CV2_RUN"),
    "belt3": ("cv3", "皮带张紧，轴承加注润滑脂", "电机运行时间", "h", 500, "time", "CV3_RUN"),
    "belt4": ("cv4", "皮带张紧，轴承加注润滑脂", "电机运行时间", "h", 500, "time", "CV4_RUN"),
    "feed": ("feeder", "推料气缸密封检查，导杆润滑", "推料次数", "次", 50000, "count", "FEED_EXT"),
    "spindle": ("cnc", "主轴润滑与冷却液更换", "主轴运转时间", "h", 250, "spindle", "CNC_RPM"),
    "clamp": ("cnc", "夹具清洁，夹紧力校验", "夹紧次数", "次", 20000, "count", "CNC_CLAMPED"),
    "atc": ("cnc", "刀库与换刀机构润滑", "换刀次数", "次", 500, "count", "CNC_TOOL_DONE"),
    "camera": ("vision", "镜头清洁，测量标定", "测量次数", "次", 10000, "count", "CAM_DONE"),
    "gripper": ("robot", "夹爪指垫与气路检查", "抓取次数", "次", 20000, "count", "ROB_GRIPPED"),
    "robot": ("robot", "关节减速机润滑", "任务次数", "次", 100000, "count", "ROB_DONE"),
    "roller": ("tote", "辊道链条润滑", "电机运行时间", "h", 300, "time", "TC1_RUN"),
    "crane": ("crane", "行走轮与钢丝绳检查", "行走里程", "km", 100, "travel", "CRANE_X"),
}
LIMITS = {"h": (1, 10000), "次": (10, 1000000), "km": (1, 5000)}
KEYS = ("used", "total", "interval", "last", "rate")


class Maintenance:
    def __init__(self, db: Recorder) -> None:
        self.db = db
        self.items = {k: dict(used=0.0, total=0.0, interval=float(v[4]), last=None, rate=0.0) for k, v in ITEMS.items()}
        self.clock = 0.0                     # 统计速率用的累计生产时间（秒）
        self._prev: dict[str, int] = {}
        self._watch = [(self.items[k], k, v[5], v[6]) for k, v in ITEMS.items()]

    # ---- 用量累计 ----
    def tick(self, dt: float, i: dict, iw: dict, running: bool) -> None:
        prev = self._prev
        first = not prev
        for it, k, kind, sig in self._watch:
            if kind == "time":
                add = dt / 3600 if i[sig] else 0.0
            elif kind == "spindle":
                add = dt / 3600 if iw[sig] > 100 else 0.0
            else:
                v = iw[sig] if kind == "travel" else i[sig]
                old = v if first else prev[k]
                prev[k] = v
                add = abs(v - old) / 1e6 if kind == "travel" else float(bool(v) and not old)
            if add:
                it["used"] += add
                it["total"] += add
                it["rate"] += add            # rate 为时间窗内的用量，配合 clock 折算每小时用量
        if running:
            self.clock += dt
            if self.clock > RATE_KEEP:       # 时间窗减半，使速率跟随近期的生产节奏
                self.clock /= 2
                for it in self.items.values():
                    it["rate"] /= 2

    @property
    def due(self) -> bool:
        return any(it["used"] >= it["interval"] for it in self.items.values())

    # ---- 操作 ----
    def done(self, key: str, note: str, now: float) -> str:
        it, d = self.items[key], ITEMS[key]
        self.db.run("INSERT INTO maint_log(ts,item,used,note) VALUES(?,?,?,?)", (now, key, round(it["used"], 3), note))
        it["used"], it["last"] = 0.0, now
        return f"{NAMES[d[0]]}：{d[1]}"

    def set_interval(self, key: str, value: float) -> None:
        lo, hi = LIMITS[ITEMS[key][3]]
        if not lo <= value <= hi:
            raise ValueError(f"保养周期应在 {lo} 到 {hi} {ITEMS[key][3]} 之间")
        self.items[key]["interval"] = float(value)

    # ---- 查询 ----
    def list(self) -> list[dict]:
        out = []
        for k, it in self.items.items():
            dev, text, basis, unit = ITEMS[k][:4]
            per_hour = it["rate"] / self.clock * 3600 if self.clock >= RATE_MIN else 0.0
            left = max(0.0, it["interval"] - it["used"])
            ratio = it["used"] / it["interval"]
            out.append(dict(id=k, device=dev, device_name=NAMES[dev], text=text, basis=basis, unit=unit, used=round(it["used"], 2),
                            total=round(it["total"], 2), interval=it["interval"], last=it["last"], ratio=round(ratio, 4),
                            state="due" if ratio >= 1 else "soon" if ratio >= 0.9 else "ok",
                            hours_left=round(left / per_hour, 1) if per_hour else None))
        return out

    def log(self, limit: int = 200) -> list[dict]:
        rows = self.db.query("SELECT * FROM maint_log ORDER BY id DESC LIMIT ?", (limit,))
        for r in rows:
            d = ITEMS.get(r["item"])
            r["device_name"], r["text"], r["unit"] = (NAMES[d[0]], d[1], d[3]) if d else (r["item"], "", "")
        return rows

    # ---- 掉电保持 ----
    def dump(self) -> dict:
        return dict(clock=self.clock, items={k: [it[x] for x in KEYS] for k, it in self.items.items()})

    def restore(self, d: dict) -> None:
        self.clock = d["clock"]
        for k, v in d["items"].items():
            if k in self.items:
                self.items[k].update(zip(KEYS, v))
