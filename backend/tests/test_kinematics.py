import math

import pytest

from app.plant import layout as L
from app.plant.kinematics import Unreachable, fk, ik_down
from app.plant.robot import to_local

TARGETS = [(L.PICK_X, L.BELT_Y + L.PART_H / 2, 0.0), (L.PICK_X, L.HOVER_Y, 0.0)]
TARGETS += [(L.TOTE_LOAD_X + x, y, L.TOTE_Z + z) for x, z in L.TOTE_SLOTS for y in (0.69, L.HOVER_Y)]
TARGETS += [(bx + x, y, L.NG_Z + z) for bx in (L.REWORK_X, L.SCRAP_X) for x in (-.15, .15) for z in (-.15, .15) for y in (0.5, L.HOVER_Y)]


@pytest.mark.parametrize("world", TARGETS)
def test_inverse_matches_forward_and_limits(world):
    p = to_local(*world)
    q = ik_down(*p)
    assert math.dist(fk(q), p) < 1e-9
    assert all(lo <= a <= hi for a, (lo, hi) in zip(q, L.ROBOT_LIMITS))
    assert abs(q[1] + q[2] + q[4] - 90) < 1e-9          # 工具保持竖直向下


def test_unreachable():
    with pytest.raises(Unreachable):
        ik_down(5, 1, 0)
