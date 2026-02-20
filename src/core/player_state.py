"""
玩家状态管理

定义CharacterPoolState（角色池状态）和WeaponPoolState（武器池状态）
关键设计：区分跨池继承和不跨池重置的状态
"""

from dataclasses import dataclass, field
from typing import Dict, Any


@dataclass
class CharacterPoolState:
    """
    角色池状态

    状态继承规则（来自up_charactor_rule.md）：
    - 跨池累计（切池不重置）：pulls_since_6star、pulls_since_5star、pending_10pulls
    - 不跨池（切池重置）：current_pool_pulls、pulls_since_current_up、奖励计数
    """

    # 跨池累计（切池不重置）
    pulls_since_6star: int = 0  # 小保底计数（第66抽起概率增长）
    pulls_since_5star: int = 0  # 10抽必5星计数

    # 当前卡池专属（切池重置）
    current_pool_pulls: int = 0     # 当前池抽数
    pulls_since_current_up: int = 0 # 大保底计数（120抽必出当期UP）
    reward_30_count: int = 0        # 30抽奖励计数
    reward_60_count: int = 0        # 60抽奖励计数
    reward_240_count: int = 0       # 240抽奖励计数

    # 待领取奖励（跨池转移）
    pending_10pulls: int = 0  # 60抽情报书（下期使用）


@dataclass
class WeaponPoolState:
    """
    武器池状态（完全独立，不与角色池共享状态）

    规则（来自arms_rule.md）：
    - 仅支持10连抽取
    - 第4次10连必出6星
    - 第8次10连必出UP
    - 第10次10连赠送常驻6星，之后每8次赠送UP
    """

    total_10pulls: int = 0      # 总10连次数
    pulls_since_6star: int = 0  # 6星保底计数（4次10连必出）
    pulls_since_up: int = 0     # UP保底计数（8次10连必出）
    gift_progress: int = 0      # 赠礼进度（10次首次赠礼，之后每8次）


@dataclass
class PlayerInventory:
    """
    玩家资产（暂未使用，预留用于策略模拟）

    包含：
    - 拥有的角色和武器
    - 各种配额（保障、集成、终点、武库）
    - 抽卡券
    """

    characters: Dict[str, Any] = field(default_factory=dict)  # id -> Character
    weapons: Dict[str, Any] = field(default_factory=dict)     # id -> Weapon

    # 配额（来自general_rule.md）
    guarantee_quota: int = 0    # 保障配额（25→1张UP券）
    integration_quota: int = 0  # 集成配额（70→5张当期UP券）
    endpoint_quota: int = 0     # 终点配额（满潜后获得）
    arsenal_quota: int = 0      # 武库配额（用于武器池）

    # 抽卡券
    pull_tickets: int = 0
