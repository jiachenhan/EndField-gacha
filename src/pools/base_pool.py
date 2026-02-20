"""
卡池基础模块

提供池切换等通用功能
"""

from src.core.player_state import CharacterPoolState
from src.core.config_loader import PoolConfig


def switch_pool(
    old_state: CharacterPoolState,
    new_pool_config: PoolConfig
) -> CharacterPoolState:
    """
    切换卡池，严格按照规则实现状态继承

    继承规则（来自up_charactor_rule.md）：
    跨池累计：
    - pulls_since_6star（小保底）
    - pulls_since_5star（10抽必5星）
    - pending_10pulls（60抽奖励）

    不跨池（重置）：
    - current_pool_pulls（当前池抽数）
    - pulls_since_current_up（大保底）
    - reward_30_count（30抽奖励计数）
    - reward_60_count（60抽奖励计数）
    - reward_240_count（240抽奖励计数）

    Args:
        old_state: 旧池状态
        new_pool_config: 新池配置

    Returns:
        CharacterPoolState: 新池状态
    """
    return CharacterPoolState(
        # 继承：跨池累计
        pulls_since_6star=old_state.pulls_since_6star,
        pulls_since_5star=old_state.pulls_since_5star,
        pending_10pulls=old_state.pending_10pulls,

        # 重置：不跨池
        current_pool_pulls=0,
        pulls_since_current_up=0,
        reward_30_count=0,
        reward_60_count=0,
        reward_240_count=0,
    )
