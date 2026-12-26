"""产线布局（单位：米）。坐标系与三维场景一致：x 沿产线方向，y 向上，z 指向观察者。

后端设备模型、运动学和前端三维场景共用这一份数据，保证画面与仿真一致。
"""
PART_W = 0.26          # 工件宽度（沿输送方向）
PART_H = 0.14
PART_GAP = 0.02        # 工件在皮带上堆积时的最小间隙

BELT_Y = 0.85          # 主线皮带上表面高度
LINE_Z = 0.0

# 主输送线分段：名称 -> (起点, 终点)
CONVEYORS = {
    "CV1": (-11.2, -5.7),
    "CV2": (-5.7, -2.6),
    "CV3": (-2.6, 1.0),
    "CV4": (1.0, 3.25),
}
FEED_X = -10.6         # 上料落料点
ST1_X = -5.95          # 加工前排队挡停
CNC_X = -4.4           # 加工定位点（ST2）
VIS_X = -0.6           # 视觉检测定位点（ST3）
PICK_X = 2.95          # 机器人抓取点（固定挡块）

# 光电传感器安装位置
SENSORS = {
    "S1_FEED": FEED_X,
    "S2_QUEUE": ST1_X,
    "S3_CNC": CNC_X,
    "S4_CNC_OUT": -3.1,
    "S5_VISION": VIS_X,
    "S6_PICK": PICK_X,
}

# 机器人（基座朝向 -x，J1=0 时正对抓取点）
ROBOT_X, ROBOT_Z = 4.6, 0.0
ROBOT = dict(h0=0.80, a1=0.18, a2=0.95, a3=0.12, d4=0.95, d6=0.34)
ROBOT_LIMITS = [(-170, 170), (-70, 120), (-110, 100), (-180, 180), (-125, 125), (-350, 350)]
ROBOT_VMAX = [120, 110, 120, 200, 200, 260]   # 各轴最大速度（度/秒）
HOVER_Y = 1.42         # 安全移动高度

REWORK_X, SCRAP_X, NG_Z = 4.05, 5.15, 1.5
NG_BOX_Y = 0.42        # 不合格品箱内底面高度
NG_CAPACITY = 12

# 料箱线
TOTE_Z = -1.6
TOTE_Y = 0.60          # 辊道上表面高度
TOTE_L, TOTE_W, TOTE_H = 0.72, 0.62, 0.28
TOTE_FLOOR = 0.02
TOTE_SLOTS = [(-0.17, -0.145), (0.17, -0.145), (-0.17, 0.145), (0.17, 0.145)]
TC = {"TC1": (1.5, 5.5), "TC2": (5.5, 9.4)}
TOTE_FEED_X = 2.0
TOTE_LOAD_X = 4.6
TOTE_IN_X = 9.0        # 入库取箱位
TOTE_STACK_MAX = 12

# 立体仓库
RACK_COLS, RACK_LEVELS = 8, 5
RACK_X0, RACK_PITCH_X = 9.0, 0.95
RACK_Y0, RACK_PITCH_Y = 0.50, 0.75
AISLE_Z, RACK_Z = -2.9, -4.2
OUT_X = RACK_X0 + 2 * RACK_PITCH_X
OUT_Z0, OUT_Z1 = -1.6, 2.6   # 出库输送线
CRANE_FORK = 1.3

MAGAZINE_MAX = 60


def rack_pos(col: int, level: int) -> tuple[float, float]:
    """货位（1 起始）-> 堆垛机坐标 (x, y)。"""
    return RACK_X0 + (col - 1) * RACK_PITCH_X, RACK_Y0 + (level - 1) * RACK_PITCH_Y


def as_dict() -> dict:
    return {k: v for k, v in globals().items() if k.isupper()}
