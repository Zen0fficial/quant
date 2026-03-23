from __future__ import annotations

from dataclasses import dataclass
from math import sqrt

import pandas as pd


SECONDS_PER_YEAR = 365.25 * 24 * 60 * 60


@dataclass(slots=True)
class TradeSummary:
    total_entries: int
    completed_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    avg_win_return: float
    avg_loss_return: float
    profit_factor: float
    cumulative_trade_return: float


def infer_periods_per_year(time_key: pd.Series) -> float:
    timestamps = pd.to_datetime(time_key)
    if len(timestamps) < 2:
        return 252.0

    deltas = timestamps.sort_values().diff().dropna().dt.total_seconds()
    if deltas.empty:
        return 252.0

    median_seconds = float(deltas.median())
    if median_seconds <= 0:
        return 252.0

    periods_per_year = SECONDS_PER_YEAR / median_seconds
    return max(periods_per_year, 1.0)


def compute_annualized_return(equity: pd.Series, periods_per_year: float) -> float:
    if equity.empty:
        return 0.0
    periods = len(equity)
    if periods <= 1:
        return 0.0
    ending_equity = float(equity.iloc[-1])
    if ending_equity <= 0:
        return -1.0
    return ending_equity ** (periods_per_year / periods) - 1.0


def compute_annualized_volatility(returns: pd.Series, periods_per_year: float) -> float:
    if returns.empty:
        return 0.0
    volatility = float(returns.std(ddof=0))
    if volatility <= 0:
        return 0.0
    return volatility * sqrt(periods_per_year)


def compute_downside_volatility(returns: pd.Series, periods_per_year: float) -> float:
    downside_returns = returns[returns < 0]
    if downside_returns.empty:
        return 0.0
    downside_volatility = float(downside_returns.std(ddof=0))
    if downside_volatility <= 0:
        return 0.0
    return downside_volatility * sqrt(periods_per_year)


def safe_ratio(numerator: float, denominator: float) -> float:
    if abs(denominator) < 1e-12:
        return 0.0
    return numerator / denominator


def summarize_long_only_trades(
    close: pd.Series,
    position: pd.Series,
) -> TradeSummary:
    if close.empty or position.empty:
        return TradeSummary(
            total_entries=0,
            completed_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate=0.0,
            avg_win_return=0.0,
            avg_loss_return=0.0,
            profit_factor=0.0,
            cumulative_trade_return=0.0,
        )

    working = pd.DataFrame({"close": close.astype(float), "position": position.astype(int)}).copy()
    working["position_change"] = working["position"].diff().fillna(working["position"])
    entry_idx = working.index[working["position_change"] > 0].tolist()
    exit_idx = working.index[working["position_change"] < 0].tolist()

    total_entries = len(entry_idx)
    if not entry_idx or not exit_idx:
        return TradeSummary(
            total_entries=total_entries,
            completed_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate=0.0,
            avg_win_return=0.0,
            avg_loss_return=0.0,
            profit_factor=0.0,
            cumulative_trade_return=0.0,
        )

    trade_returns: list[float] = []
    exit_pointer = 0
    for start_idx in entry_idx:
        while exit_pointer < len(exit_idx) and exit_idx[exit_pointer] <= start_idx:
            exit_pointer += 1
        if exit_pointer >= len(exit_idx):
            break
        end_idx = exit_idx[exit_pointer]
        entry_price = float(working.loc[start_idx, "close"])
        exit_price = float(working.loc[end_idx, "close"])
        if entry_price > 0:
            trade_returns.append(exit_price / entry_price - 1.0)
        exit_pointer += 1

    if not trade_returns:
        return TradeSummary(
            total_entries=total_entries,
            completed_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate=0.0,
            avg_win_return=0.0,
            avg_loss_return=0.0,
            profit_factor=0.0,
            cumulative_trade_return=0.0,
        )

    completed_trades = len(trade_returns)
    winners = [value for value in trade_returns if value > 0]
    losers = [value for value in trade_returns if value < 0]

    gross_profit = sum(winners)
    gross_loss = abs(sum(losers))
    cumulative_trade_return = float((pd.Series(trade_returns) + 1.0).prod() - 1.0)

    return TradeSummary(
        total_entries=total_entries,
        completed_trades=completed_trades,
        winning_trades=len(winners),
        losing_trades=len(losers),
        win_rate=safe_ratio(len(winners), completed_trades),
        avg_win_return=float(sum(winners) / len(winners)) if winners else 0.0,
        avg_loss_return=float(sum(losers) / len(losers)) if losers else 0.0,
        profit_factor=safe_ratio(gross_profit, gross_loss) if gross_loss > 0 else 0.0,
        cumulative_trade_return=cumulative_trade_return,
    )

