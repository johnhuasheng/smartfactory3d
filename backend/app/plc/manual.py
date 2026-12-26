"""手动模式：单机点动操作及其联锁条件。"""
from __future__ import annotations

from typing import TYPE_CHECKING

from ..plant import layout as L

if TYPE_CHECKING:
    from .program import Program

# 开关型手动指令：名称 -> (中文名, 是否会移动物料, 置 1 时的动作, 置 0 时的动作)
SWITCHES = {
    "CV1": ("上料输送机", True, "运行", "停止"), "CV2": ("加工输送机", True, "运行", "停止"),
    "CV3": ("检测输送机", True, "运行", "停止"), "CV4": ("抓取输送机", True, "运行", "停止"),
    "TC1": ("料箱辊道 1 ", True, "运行", "停止"), "TC2": ("料箱辊道 2 ", True, "运行", "停止"),
    "OC": ("出库输送机", False, "运行", "停止"), "FEED_PUSH": ("推料气缸", True, "伸出推料", "缩回"),
    "ST1": ("排队挡停", True, "放行", "复位"), "ST2": ("加工位挡停", True, "放行", "复位"),
    "ST3": ("检测位挡停", True, "放行", "复位"), "ST4": ("装箱位挡停", True, "放行", "复位"),
    "TOTE_DISP": ("空箱供给机", True, "下放空箱", "停止下放"), "CNC_DOOR": ("加工门", False, "关闭", "打开"),
    "CNC_CLAMP": ("夹具", False, "夹紧", "松开"), "CNC_COOLANT": ("冷却液泵", False, "开启", "关闭"),
    "CAM_LIGHT": ("检测光源", False, "点亮", "关闭"),
}
JOG_DEADMAN = 0.5     # 点动保持信号中断后自动停止（秒）


class ManualControl:
    def __init__(self, prog: "Program") -> None:
        self.p = prog
        self.sw: dict[str, bool] = {}
        self.task: dict | None = None     # 正在执行的手动任务
        self.jog = 0
        self.jog_t = 0.0

    def release(self) -> None:
        self.sw.clear()
        self.task, self.jog = None, 0

    # ---- 指令入口 ----
    def _guard(self) -> str | None:
        p = self.p
        if p.mode != "manual":
            return "请先切换到手动模式"
        if p.state in ("estop", "fault"):
            return "存在急停或故障，请先复位"
        return None

    def switch(self, name: str, on: bool) -> tuple[bool, str]:
        if name not in SWITCHES:
            return False, f"未知手动指令：{name}"
        err = self._guard()
        if err:
            return False, err
        i = self.p.I
        label, moves, act_on, act_off = SWITCHES[name]
        if name == "CV2" and on and not (i["CNC_OPEN"] and i["CNC_UNCLAMPED"]):
            return False, "联锁：加工门未打开或夹具未松开，加工输送机不能运行"
        if name in ("CNC_DOOR", "CNC_CLAMP"):
            if self.sw.get("CV2"):
                return False, "联锁：加工输送机运行中，不能操作加工门和夹具"
            if i["CNC_BUSY"]:
                return False, "联锁：加工循环进行中"
        if name == "FEED_PUSH" and on and i["S1_FEED"]:
            return False, "联锁：上料位有工件，不能推料"
        if name == "ST4" and on and self.p.robot.step == 4:
            return False, "联锁：机器人正在装箱"
        self.sw[name] = on
        if moves and on:
            self.p.track_lost = True
        msg = label + (act_on if on else act_off)
        self.p.log(f"手动：{msg}", "operate")
        return True, msg

    def run_task(self, name: str, **a) -> tuple[bool, str]:
        err = self._guard()
        if err:
            return False, err
        if self.task:
            return False, f"正在执行：{self.task['label']}，请稍候"
        i = self.p.I
        if name in ("robot_home", "gripper") and not i["DOOR_OK"]:
            return False, "联锁：安全门未关闭"
        if name == "robot_home":
            t = dict(label="机器人回原点", px="ROB", w={"ROB_JOB": 5})
        elif name == "crane_home":
            t = dict(label="堆垛机回原点", px="CRANE", w={"CRANE_TASK": 3})
        elif name == "crane_goto":
            col, lvl = int(a.get("col", 0)), int(a.get("level", 0))
            if not (1 <= col <= L.RACK_COLS and 1 <= lvl <= L.RACK_LEVELS):
                return False, "目标货位超出范围"
            t = dict(label=f"堆垛机移动到 {col} 列 {lvl} 层", px="CRANE", w={"CRANE_TASK": 4, "CRANE_COL": col, "CRANE_LEVEL": lvl})
        elif name == "tool_change":
            if i["CNC_BUSY"]:
                return False, "联锁：加工循环进行中"
            t = dict(label="手动换刀", bit="CNC_TOOL", done="CNC_TOOL_DONE")
        elif name == "cam_trigger":
            if not i["CAM_READY"]:
                return False, "相机未就绪"
            t = dict(label="相机单次测量", bit="CAM_TRIG", done="CAM_DONE")
        else:
            return False, f"未知手动任务：{name}"
        self.task = dict(t, name=name, t=0.0, phase=0)
        self.p.log(f"手动：{t['label']}", "operate")
        return True, f"{t['label']}已开始"

    def set_jog(self, axis: int) -> tuple[bool, str]:
        err = self._guard()
        if err:
            return False, err
        if self.task:
            return False, "机器人或堆垛机任务执行中，不能点动"
        if axis and not self.p.I["DOOR_OK"]:
            return False, "联锁：安全门未关闭"
        self.jog, self.jog_t = max(-6, min(6, int(axis))), 0.0
        return True, "点动"

    # ---- 周期执行 ----
    def scan(self, dt: float) -> None:
        self.jog_t += dt
        if self.jog_t > JOG_DEADMAN:
            self.jog = 0
        i, t = self.p.I, self.task
        if self.sw.get("FEED_PUSH") and i["FEED_EXT"]:
            self.sw["FEED_PUSH"] = False          # 单次推料，到位自动缩回
        if self.sw.get("TOTE_DISP") and i["TOTE_DISP_DONE"]:
            self.sw["TOTE_DISP"] = False
        if not t:
            return
        t["t"] += dt
        done = i[t.get("done") or t["px"] + "_DONE"]
        if t["phase"] == 0 and not done:
            t["phase"] = 1
        elif t["phase"] == 1 and done:
            t["phase"] = 2
            if t["name"] == "tool_change":
                self.p.cnc.tool_count = 0
            if t["name"] == "cam_trigger":
                dev = self.p.IW["CAM_DEV"] / 10
                self.p.log("手动测量结果：" + ("检测位无已加工工件" if dev >= 900 else f"偏差 {dev:+.1f} µm"))
        elif t["phase"] == 2 and not done:
            self.p.log(f"{t['label']}完成")
            self.task = None
        elif t["t"] > 40:
            self.p.log(f"{t['label']}超时，已取消")
            self.task = None

    def apply(self, q: dict, w: dict) -> None:
        q.update(self.sw)
        q["CNC_ENABLE"] = q["ROB_ENABLE"] = q["CRANE_ENABLE"] = True
        q["CNC_START"] = q["ROB_START"] = q["CRANE_START"] = False
        t = self.task
        if t:
            on = t["phase"] == 1
            if "bit" in t:
                q[t["bit"]] = on
            else:
                w.update(t["w"])
                q[t["px"] + "_START"] = on
        w["ROB_JOG_AXIS"] = self.jog

    def status(self) -> dict:
        return dict(switches=self.sw, task=self.task["label"] if self.task else None, jog=self.jog)
