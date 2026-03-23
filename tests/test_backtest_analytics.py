from __future__ import annotations

import pandas as pd

from futu_quant.analytics import infer_periods_per_year
from futu_quant.backtest import run_long_only_backtest


def _frame_from_closes(closes: list[float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "time_key": pd.date_range("2024-01-01", periods=len(closes), freq="D"),
            "close": closes,
        }
    )


def test_infer_periods_per_year_daily_data() -> None:
    frame = _frame_from_closes([10, 11, 12, 13, 14])
    periods_per_year = infer_periods_per_year(frame["time_key"])
    assert 360.0 <= periods_per_year <= 366.0


def test_backtest_exposes_richer_risk_metrics() -> None:
    frame = _frame_from_closes([10, 9, 8, 9, 10, 11, 12, 13, 14, 15, 14, 13, 12, 11, 10])
    result = run_long_only_backtest(frame, short_window=2, long_window=3)

    assert result.total_return > 0
    assert result.annualized_return > 0
    assert result.annualized_volatility >= 0
    assert result.sharpe_ratio > 0
    assert result.sortino_ratio >= 0
    assert result.calmar_ratio > 0
    assert 0.0 <= result.exposure_ratio <= 1.0

    summary = result.trade_summary
    assert summary.total_entries == 1
    assert summary.completed_trades == 1
    assert summary.winning_trades == 1
    assert summary.losing_trades == 0
    assert summary.win_rate == 1.0
    assert summary.avg_win_return > 0
    assert summary.cumulative_trade_return > 0


def test_backtest_trade_summary_handles_losing_trade() -> None:
    frame = _frame_from_closes([10, 9, 8, 9, 10, 11, 10, 9, 8, 9, 10, 9, 8])
    result = run_long_only_backtest(frame, short_window=2, long_window=3)

    summary = result.trade_summary
    assert summary.total_entries >= 1
    assert summary.completed_trades == 1
    assert summary.winning_trades == 0
    assert summary.losing_trades == 1
    assert summary.win_rate == 0.0
    assert summary.avg_loss_return < 0
    assert summary.cumulative_trade_return < 0
