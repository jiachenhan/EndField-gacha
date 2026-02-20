"""
核心数据实体定义

包含Character（角色）、Weapon（武器）、PullResult（抽卡结果）等数据类
"""

from dataclasses import dataclass
from enum import Enum
from typing import Union


class Rarity(Enum):
    """稀有度枚举"""
    STAR_4 = 4
    STAR_5 = 5
    STAR_6 = 6


class CharacterType(Enum):
    """角色类型枚举"""
    CURRENT_UP = "current_up"      # 当期UP
    PREVIOUS_UP = "previous_up"    # 之前UP（前2期）
    PERMANENT = "permanent"         # 常驻


@dataclass
class Character:
    """角色实体"""
    id: str
    name: str
    rarity: Rarity
    char_type: CharacterType
    potential: int = 0  # 0-5潜（满潜需6张同卡）


@dataclass
class Weapon:
    """武器实体"""
    id: str
    name: str
    rarity: Rarity
    is_up: bool = False  # 是否为当期UP武器
    potential: int = 0   # 0-4潜（满潜需5张同卡）


@dataclass
class PullResult:
    """单次抽卡结果"""
    item: Union[Character, Weapon]  # 获得的物品
    is_guaranteed: bool             # 是否保底触发
    bonus_items: list               # 额外奖励（30抽、60抽、240抽等）
