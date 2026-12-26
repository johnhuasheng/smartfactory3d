"""虚拟设备驱动（默认）：I/O 映像直接与虚拟工厂交换。"""
from ..plant.plant import Plant
from .base import IODriver


class VirtualDriver(IODriver):
    name, title, external = "virtual", "虚拟设备", False

    def __init__(self, plant: Plant) -> None:
        self.plant = plant

    def read(self, i: dict, iw: dict) -> None:
        self.plant.read(i, iw)

    def write(self, q: dict, qw: dict) -> None:
        pass            # 输出映像由运行时在推进虚拟工厂时直接传入
