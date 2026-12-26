"""六轴机械臂运动学（球形腕结构，局部坐标系：x 向前、y 向上、z 向右）。

关节正方向定义与前端三维关节层级一致：
J1 绕 +y；J2/J3/J5 俯仰（绕 -z，向前下为正）；J4/J6 绕小臂/工具轴 +x。
J2=0 时大臂竖直，J3=0 且 J2=0 时小臂水平。
"""
from __future__ import annotations

import math

from .layout import ROBOT as G

_L3 = math.hypot(G["d4"], G["a3"])
_BETA = math.atan2(G["a3"], G["d4"])
HOME = [0.0, -12.0, 32.0, 0.0, 70.0, 0.0]


class Unreachable(ValueError):
    pass


def ik_down(x: float, y: float, z: float, yaw: float = 0.0) -> list[float]:
    """工具竖直向下时的逆解。(x, y, z) 为夹爪中心点，返回关节角（度）。"""
    q1 = math.atan2(-z, x)
    r = math.hypot(x, z) - G["a1"]
    h = y + G["d6"] - G["h0"]
    d = math.hypot(r, h)
    if not abs(G["a2"] - _L3) < d < G["a2"] + _L3:
        raise Unreachable(f"目标点超出工作空间: {x:.2f},{y:.2f},{z:.2f}")
    gamma = math.atan2(h, r)
    alpha = math.acos((G["a2"] ** 2 + d * d - _L3 ** 2) / (2 * G["a2"] * d))
    up = gamma + alpha
    q2 = math.pi / 2 - up
    ex, ey = G["a2"] * math.cos(up), G["a2"] * math.sin(up)
    phi = _BETA - math.atan2(h - ey, r - ex)
    q3 = phi - q2
    q5 = math.pi / 2 - phi
    return [math.degrees(v) for v in (q1, q2, q3, 0.0, q5, q1 - yaw)]


def _mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def _rot(axis: str, deg: float):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    if axis == "x":
        return [[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1]]
    if axis == "y":
        return [[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1]]
    return [[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]


def _tr(x: float, y: float, z: float):
    return [[1, 0, 0, x], [0, 1, 0, y], [0, 0, 1, z], [0, 0, 0, 1]]


def fk(q: list[float]) -> tuple[float, float, float]:
    """六轴正解，返回夹爪中心点局部坐标。"""
    m = _rot("y", q[0])
    for t in (_tr(G["a1"], G["h0"], 0), _rot("z", -q[1]), _tr(0, G["a2"], 0), _rot("z", -q[2]),
              _rot("x", q[3]), _tr(G["d4"], G["a3"], 0), _rot("z", -q[4]), _rot("x", q[5]), _tr(G["d6"], 0, 0)):
        m = _mul(m, t)
    return m[0][3], m[1][3], m[2][3]
