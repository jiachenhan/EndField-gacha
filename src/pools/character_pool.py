"""
UP角色池模拟器

实现角色池的所有机制：
- 动态概率（小保底：第66抽起+5%）
- 大保底（120抽必出当期UP）
- UP概率分配（50%当期UP）
- 奖励系统（30/60/240抽）
- 10抽必5星
"""

import random
from src.core.entities import Character, CharacterType, Rarity, PullResult
from src.core.player_state import CharacterPoolState
from src.core.config_loader import CONFIG, PoolConfig


class CharacterPool:
    """UP角色池"""

    def __init__(self, pool_config: PoolConfig):
        """
        初始化角色池

        Args:
            pool_config: 卡池配置（包含当期UP、之前UP、常驻等）
        """
        self.config = pool_config

        # 从CONFIG加载常量
        self.base_prob = CONFIG.char_pool_prob
        self.pity_params = CONFIG.char_pity_params
        self.guarantee_up = CONFIG.char_guarantee_up
        self.up_rate = CONFIG.char_up_rate
        self.rewards = CONFIG.char_rewards

        # 构建角色列表
        self._build_character_lists()

    def _build_character_lists(self):
        """构建不同稀有度和类型的角色列表"""
        # 当期UP（6星）
        self.current_up_char = Character(
            id=self.config.current_up,
            name=self.config.current_up,  # 简化配置，使用ID作为名称
            rarity=Rarity.STAR_6,
            char_type=CharacterType.CURRENT_UP
        )

        # 之前UP（6星）
        self.previous_up_chars = [
            Character(
                id=char_id,
                name=char_id,  # 简化配置，使用ID作为名称
                rarity=Rarity.STAR_6,
                char_type=CharacterType.PREVIOUS_UP
            )
            for char_id in self.config.previous_ups
        ]

        # 常驻6星
        self.permanent_6star_chars = [
            Character(
                id=char_id,
                name=char_id,  # 简化配置，使用ID作为名称
                rarity=Rarity.STAR_6,
                char_type=CharacterType.PERMANENT
            )
            for char_id in self.config.permanent
        ]

        # 所有非当期UP的6星（用于非UP抽取）
        self.other_6star_chars = self.previous_up_chars + self.permanent_6star_chars

        # 5星和4星角色（简化处理，使用通用角色）
        self.star_5_chars = [
            Character(
                id=f"5star_{i}",
                name=f"5星角色{i}",
                rarity=Rarity.STAR_5,
                char_type=CharacterType.PERMANENT
            )
            for i in range(10)  # 假设有10个5星
        ]

        self.star_4_chars = [
            Character(
                id=f"4star_{i}",
                name=f"4星角色{i}",
                rarity=Rarity.STAR_4,
                char_type=CharacterType.PERMANENT
            )
            for i in range(20)  # 假设有20个4星
        ]

    def calculate_6star_probability(self, pulls_since_6star: int) -> float:
        """
        计算当前抽6星概率（含小保底动态增长）

        Args:
            pulls_since_6star: 距离上次6星的抽数

        Returns:
            当前抽6星的概率

        规则（来自up_charactor_rule.md）：
        - 第66抽前（pulls_since_6star < 65）：0.8%
        - 第66抽起（pulls_since_6star >= 65）：每抽+5%，min自然封顶100%

        注：pulls_since_6star 在本次概率结算前读取，第N抽对应 pulls_since_6star=N-1。
        第66抽时 pulls_since_6star=65；0.8% + (65-65+1)*5% = 5.8%
        第85抽时 pulls_since_6star=84；0.8% + 20*5% = 100.8% → 100%
        """
        pity_start = self.pity_params['start']
        pity_increment = self.pity_params['increment']

        if pulls_since_6star < pity_start:
            return self.base_prob['star_6']
        else:
            additional = (pulls_since_6star - pity_start + 1) * pity_increment
            return min(1.0, self.base_prob['star_6'] + additional)

    def pull_once(self, state: CharacterPoolState) -> PullResult:
        """
        执行单次抽卡

        Args:
            state: 当前卡池状态（会被修改）

        Returns:
            PullResult: 抽卡结果
        """
        # 1. 大保底检查：120抽必出当期UP
        # pulls_since_current_up=119表示已经119抽没出，当前是第120抽
        if state.pulls_since_current_up >= self.guarantee_up - 1:
            return self._pull_guaranteed_current_up(state)

        # 2. 10抽必5星检查（pulls_since_5star=9表示已经9抽没出，这次是第10抽）
        if state.pulls_since_5star >= 9:
            return self._pull_guaranteed_5star_or_above(state)

        # 3. 正常抽卡流程
        return self._pull_normal(state)

    def _pull_guaranteed_current_up(self, state: CharacterPoolState) -> PullResult:
        """大保底触发：强制返回当期UP"""
        # 重置大保底计数
        state.pulls_since_current_up = 0
        state.pulls_since_6star = 0
        state.pulls_since_5star = 0

        # 更新其他计数
        state.current_pool_pulls += 1
        state.reward_30_count += 1
        state.reward_60_count += 1
        state.reward_240_count += 1

        # 检查奖励
        bonuses = self._check_bonus_rewards(state)

        return PullResult(
            item=self.current_up_char,
            is_guaranteed=True,
            bonus_items=bonuses
        )

    def _pull_guaranteed_5star_or_above(self, state: CharacterPoolState) -> PullResult:
        """10抽保底：必出5星或6星"""
        # 6星概率
        prob_6star = self.calculate_6star_probability(state.pulls_since_6star)

        if random.random() < prob_6star:
            # 出6星
            return self._pull_6star(state)
        else:
            # 出5星
            return self._pull_5star(state)

    def _pull_normal(self, state: CharacterPoolState) -> PullResult:
        """正常抽卡流程（基于概率）"""
        # 计算6星概率
        prob_6star = self.calculate_6star_probability(state.pulls_since_6star)

        # 决定稀有度
        rand = random.random()

        if rand < prob_6star:
            # 出6星
            return self._pull_6star(state)
        elif rand < prob_6star + self.base_prob['star_5']:
            # 出5星
            return self._pull_5star(state)
        else:
            # 出4星
            return self._pull_4star(state)

    def _pull_6star(self, state: CharacterPoolState) -> PullResult:
        """抽到6星的处理"""
        # 重置小保底
        state.pulls_since_6star = 0
        state.pulls_since_5star = 0

        # 选择6星角色（50%当期UP，50%其他）
        if random.random() < self.up_rate:
            # 当期UP
            selected_char = self.current_up_char
            # 重置大保底
            state.pulls_since_current_up = 0
        else:
            # 其他6星（之前UP + 常驻）
            selected_char = random.choice(self.other_6star_chars)
            state.pulls_since_current_up += 1

        # 更新其他计数
        state.current_pool_pulls += 1
        state.reward_30_count += 1
        state.reward_60_count += 1
        state.reward_240_count += 1

        # 检查奖励
        bonuses = self._check_bonus_rewards(state)

        return PullResult(
            item=selected_char,
            is_guaranteed=False,
            bonus_items=bonuses
        )

    def _pull_5star(self, state: CharacterPoolState) -> PullResult:
        """抽到5星的处理"""
        # 重置5星保底
        state.pulls_since_5star = 0

        # 小保底计数+1
        state.pulls_since_6star += 1
        state.pulls_since_current_up += 1

        # 选择5星角色
        selected_char = random.choice(self.star_5_chars)

        # 更新其他计数
        state.current_pool_pulls += 1
        state.reward_30_count += 1
        state.reward_60_count += 1
        state.reward_240_count += 1

        # 检查奖励
        bonuses = self._check_bonus_rewards(state)

        return PullResult(
            item=selected_char,
            is_guaranteed=False,
            bonus_items=bonuses
        )

    def _pull_4star(self, state: CharacterPoolState) -> PullResult:
        """抽到4星的处理"""
        # 所有保底计数+1
        state.pulls_since_6star += 1
        state.pulls_since_5star += 1
        state.pulls_since_current_up += 1

        # 选择4星角色
        selected_char = random.choice(self.star_4_chars)

        # 更新其他计数
        state.current_pool_pulls += 1
        state.reward_30_count += 1
        state.reward_60_count += 1
        state.reward_240_count += 1

        # 检查奖励
        bonuses = self._check_bonus_rewards(state)

        return PullResult(
            item=selected_char,
            is_guaranteed=False,
            bonus_items=bonuses
        )

    def _check_bonus_rewards(self, state: CharacterPoolState) -> list:
        """
        检查是否触发奖励

        规则（来自up_charactor_rule.md）：
        - 30抽：赠送10抽（立即可用），每池一次性
          注：赠送的10抽不计入保底计数（pulls_since_6star等），待后续模拟bonus plays时处理
        - 60抽：下个卡池10抽，每池一次性
        - 240抽：直接获得当期UP，每240抽重复触发

        Returns:
            bonus_items: [(奖励类型, 奖励内容), ...]
        """
        bonuses = []

        # 30抽加急奖励（每池一次，计数恰好等于阈值时触发）
        if state.reward_30_count == self.rewards['pull_30']:
            bonuses.append(('instant_10pulls', 10))

        # 60抽情报书（每池一次）
        if state.reward_60_count == self.rewards['pull_60']:
            bonuses.append(('next_pool_10pulls', 10))
            state.pending_10pulls += 10

        # 240抽信物（可重复：每240抽触发一次，计数减去阈值后继续累积）
        if state.reward_240_count >= self.rewards['pull_240']:
            bonuses.append(('guaranteed_up', self.current_up_char))
            state.reward_240_count -= self.rewards['pull_240']

        return bonuses
