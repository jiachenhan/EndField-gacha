"""
角色池测试用例（TDD - 先写测试）

基于 up_charactor_rule.md 编写完备的测试用例
确保实现100%符合规则文档
"""

import pytest
from src.core.entities import Rarity
from src.core.player_state import CharacterPoolState
from src.core.config_loader import CONFIG


# 测试夹具
@pytest.fixture
def test_pool_config():
    """测试用卡池配置"""
    return CONFIG.pool


@pytest.fixture
def test_pool(test_pool_config):
    """导入会失败，因为CharacterPool还未实现"""
    from src.pools.character_pool import CharacterPool
    return CharacterPool(test_pool_config)


# ===== 测试1: 基础概率（来自up_charactor_rule.md） =====
class TestBasicProbability:
    """测试基础概率：6星0.8%、5星8%、4星91.2%"""

    def test_6star_base_probability(self, test_pool):
        """
        规则：基础6星概率为0.8%
        验证方法：大数定律，100万次模拟，误差<0.1%

        注意：每次抽卡使用新的state，避免小保底和10抽必5星机制干扰
        """
        results = []

        for _ in range(100_000):  # 先用10万次测试（更快），后期可改为100万
            state = CharacterPoolState()  # 每次新state，测试基础概率
            result = test_pool.pull_once(state)
            results.append(result)

        six_star_count = sum(1 for r in results if r.item.rarity == Rarity.STAR_6)
        actual_rate = six_star_count / 100_000

        assert 0.007 < actual_rate < 0.009, \
            f"6星概率应为0.8%，实际为{actual_rate:.4%}"

    def test_5star_base_probability(self, test_pool):
        """规则：基础5星概率为8%"""
        results = []
        for _ in range(10_000):
            state = CharacterPoolState()  # 每次新state
            result = test_pool.pull_once(state)
            results.append(result)

        five_star_count = sum(1 for r in results if r.item.rarity == Rarity.STAR_5)
        actual_rate = five_star_count / 10_000

        assert 0.07 < actual_rate < 0.09, \
            f"5星概率应为8%，实际为{actual_rate:.4%}"

    def test_4star_base_probability(self, test_pool):
        """规则：基础4星概率为91.2%"""
        results = []
        for _ in range(10_000):
            state = CharacterPoolState()  # 每次新state
            result = test_pool.pull_once(state)
            results.append(result)

        four_star_count = sum(1 for r in results if r.item.rarity == Rarity.STAR_4)
        actual_rate = four_star_count / 10_000

        assert 0.90 < actual_rate < 0.93, \
            f"4星概率应为91.2%，实际为{actual_rate:.4%}"


# ===== 测试2: 小保底动态概率（来自up_charactor_rule.md） =====
class TestPitySystem:
    """测试小保底：第66抽起每抽+5%，第85抽必出"""

    def test_pity_start_at_66(self, test_pool):
        """规则：第66抽开始增长，概率=0.8%+5%=5.8%
        第66抽对应 pulls_since_6star=65（计数在本次概率结算前读取）
        """
        prob = test_pool.calculate_6star_probability(65)
        assert prob == pytest.approx(0.058, abs=1e-6), \
            f"第66抽概率应为5.8%，实际为{prob:.4%}"

    def test_pity_growth(self, test_pool):
        """规则：每抽增加5%"""
        prob_67 = test_pool.calculate_6star_probability(66)  # 第67抽
        prob_68 = test_pool.calculate_6star_probability(67)  # 第68抽
        prob_70 = test_pool.calculate_6star_probability(69)  # 第70抽

        assert prob_67 == pytest.approx(0.108, abs=1e-6), \
            f"第67抽概率应为10.8%（0.8%+2*5%），实际为{prob_67:.4%}"
        assert prob_68 == pytest.approx(0.158, abs=1e-6), \
            f"第68抽概率应为15.8%（0.8%+3*5%），实际为{prob_68:.4%}"
        assert prob_70 == pytest.approx(0.258, abs=1e-6), \
            f"第70抽概率应为25.8%（0.8%+5*5%），实际为{prob_70:.4%}"

    def test_pity_max_at_85(self, test_pool):
        """规则：第85抽概率达到100%（0.8% + 20*5% = 100.8%，取min后为100%）
        第85抽对应 pulls_since_6star=84
        """
        prob = test_pool.calculate_6star_probability(84)
        assert prob == 1.0, f"第85抽应100%出货，实际为{prob:.2%}"

        # 验证第84抽还没到100%（pulls_since_6star=83）
        prob_84 = test_pool.calculate_6star_probability(83)
        assert prob_84 < 1.0, f"第84抽不应100%，实际为{prob_84:.2%}"
        assert prob_84 == pytest.approx(0.958, abs=1e-6), \
            f"第84抽应为95.8%，实际为{prob_84:.4%}"

    def test_pity_before_66(self, test_pool):
        """规则：第66抽前保持基础概率0.8%
        第1/30/50/65抽对应 pulls_since_6star=0/29/49/64
        """
        for pull_num, psnr in [(1, 0), (30, 29), (50, 49), (65, 64)]:
            prob = test_pool.calculate_6star_probability(psnr)
            assert prob == pytest.approx(0.008, abs=1e-6), \
                f"第{pull_num}抽应为基础概率0.8%，实际为{prob:.4%}"


# ===== 测试3: 大保底（来自up_charactor_rule.md） =====
class TestGuaranteeSystem:
    """测试大保底：120抽必出当期UP"""

    def test_120_guarantee_triggers(self, test_pool):
        """规则：第120抽必定获得当期UP（已经119抽没出，当前是第120抽）"""
        state = CharacterPoolState(pulls_since_current_up=119)
        result = test_pool.pull_once(state)

        assert result.item.id == test_pool.config.current_up, \
            "第120抽应获得当期UP"
        assert result.is_guaranteed, \
            "应标记为保底触发"

    @pytest.mark.slow
    def test_guarantee_resets_after_up(self, test_pool):
        """规则：获得当期UP后，大保底计数重置"""
        state = CharacterPoolState(pulls_since_current_up=50)

        # 模拟直到获得当期UP
        max_attempts = 200
        for _ in range(max_attempts):
            result = test_pool.pull_once(state)
            if result.item.id == test_pool.config.current_up:
                break

        # 验证大保底重置
        assert state.pulls_since_current_up == 0, \
            "获得当期UP后，大保底计数应重置为0"


# ===== 测试4: UP概率分配（来自up_charactor_rule.md） =====
class TestUpDistribution:
    """测试UP概率：当期UP占50%，其他7位各约7.14%"""

    @pytest.mark.slow
    def test_current_up_rate(self, test_pool):
        """规则：抽到6星时，50%为当期UP（基础概率，排除大保底干扰）

        大保底（120抽必出UP）是独立机制，已由 TestGuaranteeSystem 覆盖。
        本测试每次出6星后重置 pulls_since_current_up，隔离大保底的累积效应，
        单独验证 UP 的基础分布是否为 50%。
        """
        six_star_results = []
        state = CharacterPoolState()

        while len(six_star_results) < 1000:
            result = test_pool.pull_once(state)
            if result.item.rarity == Rarity.STAR_6:
                six_star_results.append(result)
                # 重置大保底计数，隔离基础UP概率的测试
                state.pulls_since_current_up = 0

        current_up_count = sum(
            1 for r in six_star_results
            if r.item.id == test_pool.config.current_up
        )
        actual_rate = current_up_count / len(six_star_results)

        assert 0.45 < actual_rate < 0.55, \
            f"当期UP应占50%，实际为{actual_rate:.2%}"


# ===== 测试5: 奖励系统（来自up_charactor_rule.md） =====
class TestRewardSystem:
    """测试30抽、60抽、240抽奖励"""

    def test_30_pull_reward(self, test_pool):
        """规则：累计30抽→赠送10抽（立即可用）"""
        state = CharacterPoolState()

        # 抽29次，不应触发
        for _ in range(29):
            result = test_pool.pull_once(state)
            assert len(result.bonus_items) == 0, "前29抽不应有奖励"

        # 第30次应触发
        result = test_pool.pull_once(state)
        bonuses = [b for b in result.bonus_items if b[0] == 'instant_10pulls']
        assert len(bonuses) == 1, "第30抽应触发加急奖励"
        assert bonuses[0][1] == 10, "应赠送10抽"

    def test_60_pull_reward(self, test_pool):
        """规则：累计60抽→下个卡池10抽"""
        state = CharacterPoolState()

        for _ in range(60):
            test_pool.pull_once(state)

        # 验证pending_10pulls增加
        assert state.pending_10pulls == 10, \
            "60抽后应有10个待用抽数"

    def test_240_pull_reward(self, test_pool):
        """规则：累计240抽→直接获得当期UP"""
        state = CharacterPoolState()

        all_bonuses = []
        for _ in range(240):
            result = test_pool.pull_once(state)
            all_bonuses.extend(result.bonus_items)

        # 验证获得UP角色
        bonuses = [b for b in all_bonuses if b[0] == 'guaranteed_up']
        assert len(bonuses) > 0, "240抽应赠送当期UP"

    def test_30_pull_reward_one_time_only(self, test_pool):
        """规则：30抽加急奖励每个卡池只触发一次（不循环重置）"""
        state = CharacterPoolState()
        total_rewards = 0
        for _ in range(90):
            result = test_pool.pull_once(state)
            total_rewards += sum(1 for b in result.bonus_items if b[0] == 'instant_10pulls')
        assert total_rewards == 1, f"30抽奖励每池只应触发1次，实际{total_rewards}次"

    def test_60_pull_reward_one_time_only(self, test_pool):
        """规则：60抽情报书每个卡池只触发一次（不循环重置）"""
        state = CharacterPoolState()
        total_rewards = 0
        for _ in range(180):
            result = test_pool.pull_once(state)
            total_rewards += sum(1 for b in result.bonus_items if b[0] == 'next_pool_10pulls')
        assert total_rewards == 1, f"60抽奖励每池只应触发1次，实际{total_rewards}次"

    def test_240_pull_reward_repeating(self, test_pool):
        """规则：240抽信物可重复触发（每240抽一次，480抽应触发2次）"""
        state = CharacterPoolState()
        total_rewards = 0
        for _ in range(480):
            result = test_pool.pull_once(state)
            total_rewards += sum(1 for b in result.bonus_items if b[0] == 'guaranteed_up')
        assert total_rewards == 2, f"480抽应触发2次240抽信物，实际{total_rewards}次"

    def test_30_pull_not_reset_by_6star(self, test_pool):
        """规则：出6星不重置30抽计数，出6星的那抽也计入奖励

        使用 pulls_since_6star=84（小保底100%，第85抽必出6星，且跨池继承）确保出6星，
        reward_30_count=29 使本次抽卡同时触发30抽奖励。
        """
        state = CharacterPoolState(
            reward_30_count=29,
            pulls_since_6star=84,  # 小保底100%必出6星，且合法的跨池继承初始值
        )
        result = test_pool.pull_once(state)

        assert result.item.rarity == Rarity.STAR_6, "小保底第85抽应必出6星"
        bonuses = [b for b in result.bonus_items if b[0] == 'instant_10pulls']
        assert len(bonuses) == 1, "出6星的这抽也应触发30抽奖励（出6星不重置计数）"


# ===== 测试6: 10抽必5星（来自up_charactor_rule.md） =====
class TestTenPullGuarantee:
    """测试小保底：每10抽必出5星或6星"""

    def test_10_pull_5star_guarantee(self, test_pool):
        """规则：前9抽未出5星，第10抽必出5星或6星"""
        state = CharacterPoolState(pulls_since_5star=9)
        result = test_pool.pull_once(state)

        assert result.item.rarity in [Rarity.STAR_5, Rarity.STAR_6], \
            "第10抽必出5星或6星"

    def test_10_pull_guarantee_continuous(self, test_pool):
        """规则：连续游戏中连续4星不超过9次（第10抽必出5星或以上）"""
        state = CharacterPoolState()
        consecutive_4stars = 0
        for _ in range(1000):
            result = test_pool.pull_once(state)
            if result.item.rarity == Rarity.STAR_4:
                consecutive_4stars += 1
                assert consecutive_4stars <= 9, \
                    f"连续4星次数不应超过9，实际连续{consecutive_4stars}次"
            else:
                consecutive_4stars = 0


# ===== 测试7: 跨池继承（来自up_charactor_rule.md） =====
class TestPoolSwitching:
    """测试池切换时的状态继承"""

    def test_pity_carries_over(self):
        """规则：小保底计数跨池累计"""
        from src.pools.base_pool import switch_pool
        from src.core.config_loader import PoolConfig

        state = CharacterPoolState(pulls_since_6star=65)

        # 创建一个测试用的第二个池配置
        test_pool_2 = PoolConfig(
            id="test_pool_2",
            current_up="char_b",  # 切换到角色B作为当期UP
            previous_ups=["char_c", "char_a"],
            permanent=["perm_1", "perm_2", "perm_3", "perm_4", "perm_5"]
        )

        # 切换池
        new_state = switch_pool(state, test_pool_2)

        assert new_state.pulls_since_6star == 65, \
            "小保底计数应继承"

    def test_guarantee_resets_on_switch(self):
        """规则：大保底不跨池累计"""
        from src.pools.base_pool import switch_pool
        from src.core.config_loader import PoolConfig

        state = CharacterPoolState(
            pulls_since_current_up=80,
            reward_30_count=20
        )

        # 创建一个测试用的第二个池配置
        test_pool_2 = PoolConfig(
            id="test_pool_2",
            current_up="char_b",
            previous_ups=["char_c", "char_a"],
            permanent=["perm_1", "perm_2", "perm_3", "perm_4", "perm_5"]
        )

        # 切换池
        new_state = switch_pool(state, test_pool_2)

        assert new_state.pulls_since_current_up == 0, \
            "大保底应重置"
        assert new_state.reward_30_count == 0, \
            "奖励计数应重置"

    def test_pending_pulls_transfer(self):
        """规则：60抽情报书（待用10抽）应转移到新池"""
        from src.pools.base_pool import switch_pool
        from src.core.config_loader import PoolConfig

        state = CharacterPoolState(pending_10pulls=10)

        # 创建一个测试用的第二个池配置
        test_pool_2 = PoolConfig(
            id="test_pool_2",
            current_up="char_b",
            previous_ups=["char_c", "char_a"],
            permanent=["perm_1", "perm_2", "perm_3", "perm_4", "perm_5"]
        )

        # 切换池
        new_state = switch_pool(state, test_pool_2)

        assert new_state.pending_10pulls == 10, \
            "待用抽数应转移"


# ===== 测试9: 分布统计（期望值与分布验证）=====
class TestDistributionStats:
    """验证关键期望值和分布是否符合理论推导"""

    @pytest.mark.slow
    def test_expected_pulls_to_6star(self, test_pool):
        """验证从0开始到出6星的期望抽数符合理论值（约53.9抽）

        理论推导（数值积分，E[X] = sum P(X>n)）：
        - 基础概率 0.8%，第66抽起每抽+5%，第85抽必出（概率封顶100%）
        - 10抽必5星不影响6星保底计数，对期望值无影响
        - 理论值 ≈ 53.9，允许统计误差 ±3
        """
        pulls_list = []
        for _ in range(2000):
            state = CharacterPoolState()
            count = 0
            while True:
                count += 1
                result = test_pool.pull_once(state)
                if result.item.rarity == Rarity.STAR_6:
                    pulls_list.append(count)
                    break

        actual_mean = sum(pulls_list) / len(pulls_list)
        assert 50 < actual_mean < 58, \
            f"6星期望抽数应约为53.9，实际为{actual_mean:.2f}"

    @pytest.mark.slow
    def test_non_up_6star_equal_distribution(self, test_pool):
        """规则：非UP 6星在7位角色中均匀分布（各约14.3%）

        卡池组成：1位当期UP + 2位之前UP + 5位常驻 = 8位6星
        抽到6星时：50%为当期UP，50%均分给其余7位（各约7.14%）
        非UP 6星内部：7位各占 1/7 ≈ 14.29%
        """
        non_up_counts: dict[str, int] = {}
        total_non_up = 0
        state = CharacterPoolState()

        while total_non_up < 700:
            result = test_pool.pull_once(state)
            if result.item.rarity == Rarity.STAR_6:
                state.pulls_since_current_up = 0  # 隔离大保底，只测基础分布
                if result.item.id != test_pool.config.current_up:
                    char_id = result.item.id
                    non_up_counts[char_id] = non_up_counts.get(char_id, 0) + 1
                    total_non_up += 1

        expected_chars = len(test_pool.other_6star_chars)  # 7个非UP 6星
        expected_rate = 1.0 / expected_chars               # ≈ 14.29%

        assert len(non_up_counts) == expected_chars, \
            f"应有{expected_chars}种非UP 6星，实际{len(non_up_counts)}种"

        for char_id, count in non_up_counts.items():
            rate = count / total_non_up
            assert abs(rate - expected_rate) < 0.05, \
                f"{char_id} 占非UP 6星 {rate:.2%}，期望约{expected_rate:.2%}（容差±5%）"
