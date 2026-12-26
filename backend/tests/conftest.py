import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.runtime import Runtime  # noqa: E402


class Sim:
    """无界面快进仿真：直接驱动扫描周期，不依赖真实时间。"""

    def __init__(self, path):
        self.r = Runtime(path, "virtual")
        self.p, self.s = self.r.prog, self.r.plant
        self.r.step()

    def run(self, seconds, until=None):
        for _ in range(int(seconds / self.r.dt)):
            self.r.step()
            if until and until():
                return True
        return until is None

    def start(self):
        assert self.p.cmd_reset()[0]
        assert self.run(30, lambda: self.p.state == "idle")
        assert self.p.cmd_start()[0]

    def codes(self):
        return set(self.p.alarms.active)

    def recover(self):
        ok, msg = self.p.cmd_reset()
        assert ok, msg
        assert self.run(30, lambda: self.p.state == "idle")
        ok, msg = self.p.cmd_start()
        assert ok, msg


@pytest.fixture
def sim(tmp_path):
    s = Sim(tmp_path / "t.db")
    yield s
    s.r.db.close()
