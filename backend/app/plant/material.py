"""物料模型：坯料属性由棒料批次与切取位置决定（确定性模型，不使用随机数）。"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

PIECES_PER_BAR = 12


@dataclass
class Part:
    id: int
    product: int
    hardness: float            # 坯料硬度 HB
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    machined: float = 0.0      # 已完成的切除比例 0..1
    deviation: float | None = None   # 实际尺寸偏差（µm），加工完成时确定


@dataclass
class Tote:
    id: int
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0
    parts: list[Part | None] = field(default_factory=lambda: [None] * 4)

    @property
    def count(self) -> int:
        return sum(p is not None for p in self.parts)


def blank_hardness(n: int) -> float:
    """第 n 件坯料的硬度。

    棒料连铸后两端冷却快、硬度偏高；不同炉次之间存在成分偏差。
    炉次偏差用黄金角序列描述，结果可复现、可追溯。
    """
    bar, piece = divmod(n, PIECES_PER_BAR)
    pos = 2 * piece / (PIECES_PER_BAR - 1) - 1          # -1..1，棒料轴向位置
    end_effect = 13.0 * pos ** 4
    heat_offset = 9.0 * math.sin(bar * 2.399963)
    return 200.0 + end_effect + heat_offset
