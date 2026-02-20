"""
角色池蒙特卡洛模拟引擎

设计原则
--------
- simulate_one_pool 接受 target_pulls（目标里程碑抽数）和 free_pulls（本期免费抽）
- paid_pulls 在函数内自动计算 = target_pulls - free_pulls - pending
- run_monte_carlo 接受常量 target_pulls / free_pulls_per_pool，不再需要策略函数
- make_pool_sequence 是工厂函数，生成轮换UP角色的卡池序列

抽数来源分类
----------
  paid_pulls    : 本期额外投入（付出资源）
  free_pulls    : 本期限时免费（赠送5抽 + 商店5抽）
  pending_pulls : 上期情报书赠送（60抽里程碑奖励，计入小保底）
  bonus_pulls   : 加急奖励（30抽里程碑，即时10抽，不计入小保底）

典型用法（notebook 中）
----------------------
    from src.simulator.character_sim import make_pool_sequence, run_monte_carlo

    pool_seq = make_pool_sequence(PERM_CHARS, N_POOLS)
    all_runs = run_monte_carlo(
        pool_seq,
        target_pulls=60,       # 每期达成情报书里程碑所需基础抽数
        free_pulls_per_pool=10, # 每期限时免费（5赠 + 5商店）
        n_iter=N_ITER,
        seed=RANDOM_SEED,
    )
    # 结果：paid_pulls = 50（池1）/ 40（池2+）
"""

import random
from src.core.entities import Rarity, CharacterType
from src.core.player_state import CharacterPoolState
from src.core.config_loader import PoolConfig
from src.pools.character_pool import CharacterPool
from src.pools.base_pool import switch_pool


# ── 常量 ──────────────────────────────────────────────────────────────────

# 武库配额收益表（来自 docs/general_rule.md）
ARSENAL_QUOTA: dict[Rarity, int] = {
    Rarity.STAR_6: 2000,
    Rarity.STAR_5: 200,
    Rarity.STAR_4: 20,
}


# ── 工厂函数 ───────────────────────────────────────────────────────────────

def make_pool_sequence(perm_chars: list, n_pools: int) -> list:
    """
    构造连续多期卡池的 (CharacterPool, PoolConfig) 列表。

    每期使用不同的限定UP角色（up_1, up_2, ...），模拟游戏中的角色轮换：
    - 池i 的当期UP 为 up_{i+3}
    - 前两期UP 分别为 up_{i+2}, up_{i+1}

    Parameters
    ----------
    perm_chars : 常驻6星角色ID列表（5个）
    n_pools    : 卡池期数

    Returns
    -------
    list of (CharacterPool, PoolConfig)
    """
    up_chars = [f'up_{i + 1}' for i in range(n_pools + 2)]
    cfgs = [
        PoolConfig(
            id=f'pool_{i + 1}',
            current_up=up_chars[i + 2],
            previous_ups=[up_chars[i + 1], up_chars[i]],
            permanent=perm_chars,
        )
        for i in range(n_pools)
    ]
    pools = [CharacterPool(cfg) for cfg in cfgs]
    return list(zip(pools, cfgs))


# ── 内部辅助函数 ───────────────────────────────────────────────────────────

def _empty_pool_stats() -> dict:
    """初始化单池增量统计字典"""
    return {
        # ── 抽数来源（加总 = total_pulls）─────────────────────────────────
        'paid_pulls'      : 0,  # 本期额外付出的抽数
        'free_pulls'      : 0,  # 本期限时免费抽（赠送5 + 商店5）
        'pending_pulls'   : 0,  # 上期情报书转入的10抽（计入小保底）
        'bonus_pulls'     : 0,  # 加急奖励的即时10抽（不计入小保底）
        'total_pulls'     : 0,  # 实际消耗总抽数
        # ── 产出 ──────────────────────────────────────────────────────────
        'current_up'      : 0,  # 当期UP获得次数（含240抽信物直接赠送）
        'prev_up'         : 0,  # 前两期UP获得次数
        'perm_6star'      : 0,  # 常驻6星获得次数
        'total_6star'     : 0,  # 6星总数
        'total_5star'      : 0,  # 5星总数
        'guarantee_quota'  : 0,  # 保障配额收入（本池增量）
        'arsenal_quota'    : 0,  # 武库配额收入（本池增量）
        'integrated_quota' : 0,  # 集成配额收入（本池增量，长期满潜假设）
                                 #   4星满潜后：+5/张；5星满潜后：+20/张
    }


def _record_6star(item, stats: dict, char_inv: dict) -> None:
    """
    记录一个6星角色的获取：更新库存、保障配额和分类计数。

    保障配额规则（docs/general_rule.md）：
    - 第2-6次获得同一角色：各给50保障配额
    - 第7次起（满潜后）：给终点配额（本模拟暂不追踪）
    """
    cid = item.id
    copies = char_inv.get(cid, 0)
    if 0 < copies < 6:
        stats['guarantee_quota'] += 50
    char_inv[cid] = copies + 1

    if item.char_type == CharacterType.CURRENT_UP:
        stats['current_up'] += 1
    elif item.char_type == CharacterType.PREVIOUS_UP:
        stats['prev_up'] += 1
    else:
        stats['perm_6star'] += 1


def _do_pull(pool: CharacterPool, state: CharacterPoolState, is_bonus: bool):
    """
    执行一次抽卡。

    is_bonus=True：30抽赠送的即时bonus抽，完全不计入任何保底计数。
    所有保底计数在bonus抽前后无条件恢复——即使出了6星或当期UP也不重置保底进度。
      - pulls_since_6star      (小保底/软保底) : 不前进，不重置
      - pulls_since_5star      (10抽必5星)     : 不前进，不重置
      - pulls_since_current_up (大保底)        : 不前进，不重置
    """
    if not is_bonus:
        return pool.pull_once(state)

    s6  = state.pulls_since_6star
    s5  = state.pulls_since_5star
    sup = state.pulls_since_current_up
    result = pool.pull_once(state)
    # 无条件恢复（不管是否出货）
    state.pulls_since_6star      = s6
    state.pulls_since_5star      = s5
    state.pulls_since_current_up = sup
    return result


def _process_result(result, stats: dict, char_inv: dict) -> int:
    """
    处理单次抽卡结果：更新 stats 和 char_inv。

    Returns
    -------
    int : 本次触发的即时 bonus 抽数（来自30抽奖励）
    """
    item = result.item
    stats['arsenal_quota'] += ARSENAL_QUOTA[item.rarity]

    if item.rarity == Rarity.STAR_6:
        stats['total_6star'] += 1
        _record_6star(item, stats, char_inv)
    elif item.rarity == Rarity.STAR_5:
        stats['total_5star'] += 1
        stats['integrated_quota'] += 20  # 满潜后：每张5星 +20 集成配额
    else:
        stats['integrated_quota'] += 5   # 满潜后：每张4星 +5 集成配额

    instant_bonus = 0
    for btype, bval in result.bonus_items:
        if btype == 'instant_10pulls':
            instant_bonus += bval
        elif btype == 'guaranteed_up':
            # 240抽信物：直接赠送当期UP（不产生武库配额）
            cid = bval.id
            copies = char_inv.get(cid, 0)
            if 0 < copies < 6:
                stats['guarantee_quota'] += 50
            char_inv[cid] = copies + 1
            stats['current_up'] += 1
        # 'next_pool_10pulls': 已由 state.pending_10pulls 记录，无需额外处理

    return instant_bonus


# ── 公共接口 ───────────────────────────────────────────────────────────────

def simulate_one_pool(
    pool: CharacterPool,
    state: CharacterPoolState,
    target_pulls: int,
    free_pulls: int,
    char_inv: dict,
) -> dict:
    """
    模拟单个卡池的完整抽卡过程。

    Parameters
    ----------
    pool         : 当期角色池（已初始化）
    state        : 玩家状态（原地修改，跨池继承）
    target_pulls : 本期基础抽目标（达成情报书里程碑所需，如60）
    free_pulls   : 本期限时免费抽（赠送5 + 商店5 = 10）
    char_inv     : 跨池累计角色库存 {char_id -> 获得次数}

    抽数来源自动计算
    ----------------
    pending    = state.pending_10pulls（上期情报书转入，计入小保底）
    paid_pulls = max(0, target_pulls - free_pulls - pending)
    total_base = paid_pulls + free_pulls + pending  （== target_pulls，除非free+pending超过target）

    Returns
    -------
    dict : 本池增量统计（见 _empty_pool_stats）
    """
    stats = _empty_pool_stats()

    pending = state.pending_10pulls
    state.pending_10pulls = 0

    paid = max(0, target_pulls - free_pulls - pending)
    total_base = paid + free_pulls + pending

    stats['paid_pulls']    = paid
    stats['free_pulls']    = free_pulls
    stats['pending_pulls'] = pending

    base_done = 0
    bonus_q   = 0  # 即时 bonus 抽队列（30抽奖励，不计入小保底）

    while base_done < total_base or bonus_q > 0:
        if bonus_q > 0:
            result = _do_pull(pool, state, is_bonus=True)
            bonus_q -= 1
            stats['bonus_pulls'] += 1
        else:
            result = _do_pull(pool, state, is_bonus=False)
            base_done += 1

        stats['total_pulls'] += 1
        bonus_q += _process_result(result, stats, char_inv)

    return stats


def run_monte_carlo(
    pool_sequence: list,
    target_pulls: int,
    free_pulls_per_pool: int,
    n_iter: int,
    seed: int,
    progress_every: int = 2000,
) -> list:
    """
    角色池蒙特卡洛主循环。

    Parameters
    ----------
    pool_sequence       : list of (CharacterPool, PoolConfig)
    target_pulls        : 每期基础抽目标（如60，触发情报书里程碑）
    free_pulls_per_pool : 每期限时免费抽（赠送5 + 商店5 = 10）
    n_iter              : 迭代次数
    seed                : 随机种子
    progress_every      : 每 N 次打印进度，0 则不打印

    Returns
    -------
    list[list[dict]]
        all_runs[i][j] = 第i次迭代第j期卡池的 stats dict
    """
    random.seed(seed)
    all_runs = []

    for i in range(n_iter):
        state    = CharacterPoolState()
        char_inv = {}
        run      = []

        for j, (pool, cfg) in enumerate(pool_sequence):
            if j > 0:
                state = switch_pool(state, cfg)

            stats = simulate_one_pool(pool, state, target_pulls, free_pulls_per_pool, char_inv)
            run.append(stats)

        all_runs.append(run)

        if progress_every and (i + 1) % progress_every == 0:
            print(f'  进度: {i + 1:,} / {n_iter:,}')

    return all_runs
