"""
模拟结果统计工具

提供对 run_monte_carlo 返回值（list[list[dict]]）的常用分析函数。

函数分类
--------
per_pool_*   : 返回 list，每池一个值（长度 = n_pools）
cumulative   : 返回 np.ndarray，每次迭代的跨池合计
distribution_summary / format_summary : 分布统计与格式化输出
pulls_per_up : 每角色平均花费抽数分布（新指标）
build_summary_table : 生成逐池统计 DataFrame（便于 notebook 展示）
"""

import numpy as np
import pandas as pd
from typing import Callable


# ── 高阶统计函数 ───────────────────────────────────────────────────────────

def per_pool_stat(all_runs: list, fn: Callable) -> list:
    """
    高阶函数：对每个池子的全量样本应用 fn，返回每池的标量统计。

    Parameters
    ----------
    all_runs : run_monte_carlo 的返回值
    fn       : callable(pool_runs: list[dict]) -> float
               pool_runs 为所有迭代中该池的 stats dict 列表

    Returns
    -------
    list[float]，长度 = n_pools

    Example
    -------
    # 柯里化求均值
    from functools import partial
    _mean = lambda key, runs: np.mean([r[key] for r in runs])
    means = per_pool_stat(all_runs, partial(_mean, 'current_up'))
    """
    n_pools = len(all_runs[0])
    return [fn([r[j] for r in all_runs]) for j in range(n_pools)]


# ── 便捷包装 ───────────────────────────────────────────────────────────────

def per_pool_mean(all_runs: list, key: str) -> list:
    """每池均值，key 为 stats dict 的键。"""
    return per_pool_stat(all_runs, lambda runs: np.mean([r[key] for r in runs]))


def per_pool_prob(all_runs: list, key: str, threshold: float = 0) -> list:
    """每池 P(key > threshold)。"""
    return per_pool_stat(all_runs, lambda runs: np.mean([r[key] > threshold for r in runs]))


def cumulative(all_runs: list, key: str) -> np.ndarray:
    """每次迭代跨所有池子合计某指标。"""
    n_pools = len(all_runs[0])
    return np.array([sum(r[j][key] for j in range(n_pools)) for r in all_runs])


def cumulative_fn(all_runs: list, fn: Callable) -> np.ndarray:
    """
    高阶版：对每次迭代的 run（list[dict]）应用 fn，返回 1-D array。

    Example
    -------
    # 任意UP = current_up + prev_up 的合计
    c_aup = cumulative_fn(all_runs,
                          lambda run: sum(r['current_up'] + r['prev_up'] for r in run))
    """
    return np.array([fn(run) for run in all_runs])


# ── 分布统计 ───────────────────────────────────────────────────────────────

def distribution_summary(arr, name: str = '') -> dict:
    """
    返回数组的分布摘要字典。

    字段：name, mean, median, std, p10, p25, p75, p90
    """
    a = np.asarray(arr, dtype=float)
    return {
        'name'  : name,
        'mean'  : float(a.mean()),
        'median': float(np.median(a)),
        'std'   : float(a.std()),
        'p10'   : float(np.percentile(a, 10)),
        'p25'   : float(np.percentile(a, 25)),
        'p75'   : float(np.percentile(a, 75)),
        'p90'   : float(np.percentile(a, 90)),
    }


def format_summary(s: dict) -> str:
    """将 distribution_summary 格式化为单行字符串。"""
    return (
        f'{s["name"]}: '
        f'均值={s["mean"]:.2f}  '
        f'中位={s["median"]:.1f}  '
        f'P10={s["p10"]:.1f}  '
        f'P90={s["p90"]:.1f}'
    )


# ── 核心新指标：每角色花费抽数 ────────────────────────────────────────────

def pulls_per_up(
    all_runs: list,
    up_key: str = 'current_up',
) -> np.ndarray:
    """
    计算"每获得一个UP角色副本的平均花费抽数"分布。

    定义：total_pulls / up_copies（仅统计获得至少1个UP的迭代）

    Parameters
    ----------
    all_runs : run_monte_carlo 的返回值
    up_key   : 统计目标
        'current_up'  ：仅当期UP（默认）
        'prev_up'     ：仅前两期UP
        'any_up'      ：当期 + 前两期UP合计

    Returns
    -------
    np.ndarray（排除 up_copies=0 的迭代，避免除零）
    """
    n_pools = len(all_runs[0])
    ratios = []
    for run in all_runs:
        total_pulls = sum(r['total_pulls'] for r in run)
        if up_key == 'any_up':
            total_up = sum(r['current_up'] + r['prev_up'] for r in run)
        else:
            total_up = sum(r[up_key] for r in run)
        if total_up > 0:
            ratios.append(total_pulls / total_up)
    return np.array(ratios)


# ── 汇总表格构建 ───────────────────────────────────────────────────────────

def build_summary_table(all_runs: list, extra_rows: list | None = None) -> pd.DataFrame:
    """
    构建逐池统计 DataFrame，含标准指标行。

    Parameters
    ----------
    all_runs   : run_monte_carlo 的返回值
    extra_rows : 额外追加的行，格式 list of (label, fn)
                 fn(j: int) -> float，j 为池子索引

    Returns
    -------
    pd.DataFrame，行=指标，列=池子
    """
    n_pools = len(all_runs[0])
    pool_labels = [f'池{j + 1}' for j in range(n_pools)]

    standard_rows = [
        # ── 抽数来源明细 ────────────────────────────────────────────────
        ('付费投入抽数',          lambda j: per_pool_mean(all_runs, 'paid_pulls')[j]),
        ('限时免费抽数',          lambda j: per_pool_mean(all_runs, 'free_pulls')[j]),
        ('上期情报书（pending）', lambda j: per_pool_mean(all_runs, 'pending_pulls')[j]),
        ('加急奖励（即时）',      lambda j: per_pool_mean(all_runs, 'bonus_pulls')[j]),
        ('实际消耗总抽数',        lambda j: per_pool_mean(all_runs, 'total_pulls')[j]),
        # ── 产出 ────────────────────────────────────────────────────────
        ('P(≥1 当期UP)',          lambda j: per_pool_prob(all_runs, 'current_up')[j]),
        ('E[当期UP副本数]',       lambda j: per_pool_mean(all_runs, 'current_up')[j]),
        ('P(≥1 任意UP)',          lambda j: per_pool_stat(
            all_runs,
            lambda runs: np.mean([(r['current_up'] + r['prev_up']) > 0 for r in runs])
        )[j]),
        ('E[任意UP副本数]',       lambda j: (
            per_pool_mean(all_runs, 'current_up')[j] +
            per_pool_mean(all_runs, 'prev_up')[j]
        )),
        ('E[6星总数]',            lambda j: per_pool_mean(all_runs, 'total_6star')[j]),
        ('E[武库配额]',           lambda j: per_pool_mean(all_runs, 'arsenal_quota')[j]),
        ('E[保障配额(增量)]',     lambda j: per_pool_mean(all_runs, 'guarantee_quota')[j]),
        ('E[集成配额(增量)]',     lambda j: per_pool_mean(all_runs, 'integrated_quota')[j]),
    ]

    rows_to_use = standard_rows + (extra_rows or [])
    rows = []
    for label, fn in rows_to_use:
        row = {'指标': label}
        for j in range(n_pools):
            row[pool_labels[j]] = fn(j)
        rows.append(row)

    return pd.DataFrame(rows).set_index('指标')
