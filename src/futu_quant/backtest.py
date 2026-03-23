from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from futu_quant.analytics import (
    TradeSummary,
    compute_annualized_return,
    compute_annualized_volatility,
    compute_downside_volatility,
    infer_periods_per_year,
    safe_ratio,
    summarize_long_only_trades,
)
from futu_quant.strategy import compute_indicators


@dataclass(slots=True)
class BacktestResult:
    total_return: float
    buy_and_hold_return: float
    max_drawdown: float
    trade_count: int
    annualized_return: float
    annualized_volatility: float
    sharpe_ratio: float
    sortino_ratio: float
    calmar_ratio: float
    exposure_ratio: float
    trade_summary: TradeSummary
    equity_curve: pd.DataFrame


def run_long_only_backtest(
    frame: pd.DataFrame,
    *,
    short_window: int,
    long_window: int,
) -> BacktestResult:
    working = compute_indicators(
        frame,
        short_window=short_window,
        long_window=long_window,
    ).copy()
    working["returns"] = working["close"].pct_change().fillna(0.0)
    working["position"] = working["regime"].shift(1).fillna(0).astype(int)
    working["strategy_returns"] = working["position"] * working["returns"]
    working["equity"] = (1.0 + working["strategy_returns"]).cumprod()
    working["buy_hold_equity"] = (1.0 + working["returns"]).cumprod()

    running_peak = working["equity"].cummax()
    drawdown = working["equity"] / running_peak - 1.0
    trade_count = int(working["crossover"].abs().sum())
    periods_per_year = infer_periods_per_year(working["time_key"])
    annualized_return = compute_annualized_return(working["equity"], periods_per_year)
    annualized_volatility = compute_annualized_volatility(
        working["strategy_returns"], periods_per_year
    )
    downside_volatility = compute_downside_volatility(
        working["strategy_returns"], periods_per_year
    )
    max_drawdown = float(drawdown.min())
    trade_summary = summarize_long_only_trades(working["close"], working["position"])

    return BacktestResult(
        total_return=float(working["equity"].iloc[-1] - 1.0),
        buy_and_hold_return=float(working["buy_hold_equity"].iloc[-1] - 1.0),
        max_drawdown=max_drawdown,
        trade_count=trade_count,
        annualized_return=annualized_return,
        annualized_volatility=annualized_volatility,
        sharpe_ratio=safe_ratio(annualized_return, annualized_volatility),
        sortino_ratio=safe_ratio(annualized_return, downside_volatility),
        calmar_ratio=safe_ratio(annualized_return, abs(max_drawdown)),
        exposure_ratio=float((working["position"] > 0).mean()),
        trade_summary=trade_summary,
        equity_curve=working,
    )
