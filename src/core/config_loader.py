"""
YAML配置加载器

从config.yml加载游戏参数和玩家偏好配置
"""

import yaml
from pathlib import Path
from dataclasses import dataclass
from typing import Dict, Any, List


@dataclass
class LimitedCharacterConfig:
    """限定角色配置"""
    id: str
    desires: List[int]  # 每个潜能等级的想要分数（0-5潜，共6个值，必须递减）


@dataclass
class PermanentCharacterConfig:
    """常驻角色配置"""
    id: str
    desire: int  # 统一想要分数


@dataclass
class LimitedWeaponConfig:
    """UP武器配置"""
    id: str
    desires: List[int]  # 每个潜能等级的想要分数（0-4潜，共5个值）


@dataclass
class PermanentWeaponConfig:
    """常驻武器配置"""
    id: str
    desire: int  # 统一想要分数


@dataclass
class PoolConfig:
    """卡池配置"""
    id: str
    current_up: str      # 当期UP角色ID
    previous_ups: list   # 上期和上上期UP角色ID列表
    permanent: list      # 常驻角色ID列表


@dataclass
class GameConfig:
    """
    游戏配置（从config.yml加载）

    包含：
    - 角色池参数（概率、保底、奖励等）
    - 武器池参数
    - 卡池配置
    - 角色/武器配置（想要分数+目标数量）
    - 预算设置
    - 模拟参数
    """

    # 角色池参数
    char_pool_prob: Dict[str, float]
    char_pity_params: Dict[str, int]
    char_guarantee_up: int
    char_up_rate: float
    char_rewards: Dict[str, int]

    # 武器池参数
    weapon_pool_prob: Dict[str, float]
    weapon_up_rate: float
    weapon_guarantee: Dict[str, int]
    weapon_gift: Dict[str, int]

    # 卡池配置
    pool: PoolConfig

    # 角色配置
    limited_characters: Dict[str, LimitedCharacterConfig]     # 限定角色
    permanent_characters: Dict[str, PermanentCharacterConfig] # 常驻角色

    # 武器配置
    limited_weapons: Dict[str, LimitedWeaponConfig]       # UP武器
    permanent_weapons: Dict[str, PermanentWeaponConfig]   # 常驻武器

    # 预算设置
    budget: Dict[str, int]

    # 模拟参数
    simulation_params: Dict[str, Any]


def load_config(config_path: str | Path = "config.yml") -> GameConfig:
    """
    加载YAML配置文件

    Args:
        config_path: 配置文件路径，默认为项目根目录下的config.yml

    Returns:
        GameConfig: 游戏配置对象
    """
    # 如果是相对路径，从项目根目录加载
    if not Path(config_path).is_absolute():
        # 假设config.yml在项目根目录
        project_root = Path(__file__).parent.parent.parent
        config_path = project_root / config_path

    with open(config_path, 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)

    # 解析卡池配置
    pool_data = config['pools']['current']
    pool = PoolConfig(**pool_data)

    # 解析限定角色配置
    limited_chars = {
        char_id: LimitedCharacterConfig(id=char_id, desires=char_data['desires'])
        for char_id, char_data in config['characters']['limited'].items()
    }

    # 解析常驻角色配置
    perm_char_data = config['characters']['permanent']
    default_desire = perm_char_data['default_desire']
    permanent_chars = {
        char_id: PermanentCharacterConfig(id=char_id, desire=default_desire)
        for char_id in perm_char_data['characters']
    }

    # 解析UP武器配置
    limited_weaps = {
        weapon_id: LimitedWeaponConfig(id=weapon_id, desires=weapon_data['desires'])
        for weapon_id, weapon_data in config['weapons']['up'].items()
    }

    # 解析常驻武器配置
    perm_weapon_data = config['weapons']['permanent']
    default_weapon_desire = perm_weapon_data['default_desire']
    permanent_weaps = {
        weapon_id: PermanentWeaponConfig(id=weapon_id, desire=default_weapon_desire)
        for weapon_id in perm_weapon_data['weapons']
    }

    return GameConfig(
        # 角色池参数
        char_pool_prob=config['character_pool']['probabilities'],
        char_pity_params=config['character_pool']['pity'],
        char_guarantee_up=config['character_pool']['guarantee_up'],
        char_up_rate=config['character_pool']['up_rate'],
        char_rewards=config['character_pool']['rewards'],

        # 武器池参数
        weapon_pool_prob=config['weapon_pool']['probabilities'],
        weapon_up_rate=config['weapon_pool']['up_rate'],
        weapon_guarantee={
            'star_6': config['weapon_pool']['guarantee_6star'],
            'up': config['weapon_pool']['guarantee_up']
        },
        weapon_gift=config['weapon_pool']['gift'],

        # 卡池配置
        pool=pool,

        # 角色配置
        limited_characters=limited_chars,
        permanent_characters=permanent_chars,

        # 武器配置
        limited_weapons=limited_weaps,
        permanent_weapons=permanent_weaps,

        # 预算设置
        budget=config['budget'],

        # 模拟参数
        simulation_params=config['simulation']
    )


# 全局配置实例（延迟加载）
_config = None


def get_config() -> GameConfig:
    """获取全局配置实例（单例模式）"""
    global _config
    if _config is None:
        _config = load_config()
    return _config


# 便捷访问
CONFIG = get_config()
