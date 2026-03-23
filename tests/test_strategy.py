from __future__ import annotations

import pandas as pd

from futu_quant.backtest import run_long_only_backtest
from futu_quant.strategy import evaluate_sma_crossover


def _frame_from_closes(closes: list[float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "time_key": pd.date_range("2024-01-01", periods=len(closes), freq="D"),
            "close": closes,
        }
    )


def test_golden_cross_emits_buy_signal() -> None:
    frame = _frame_from_closes([10, 9, 8, 9, 10])
    decision = evaluate_sma_crossover(frame, short_window=2, long_window=3)
    assert decision.signal == "BUY"
    assert decision.crossed is True
    assert decision.regime == 1


def test_backtest_stays_long_only() -> None:
    frame = _frame_from_closes([10, 9, 8, 9, 10, 11, 12, 11, 10, 9, 8])
    result = run_long_only_backtest(frame, short_window=2, long_window=3)
    assert result.trade_count >= 2
    assert "equity" in result.equity_curve.columns
    assert result.equity_curve["position"].isin([0, 1]).all()
