from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yaml

from futu_quant.data import normalize_kline_frame


@dataclass(slots=True)
class StrategyConfig:
    name: str
    symbol: str
    ktype: str = "K_5M"
    autype: str = "QFQ"
    session: str = "N/A"
    history_bars: int = 250
    short_window: int = 10
    long_window: int = 30
    quantity: float = 100
    poll_interval_seconds: int = 60
    place_orders: bool = False
    trade_env: str = "SIMULATE"


@dataclass(slots=True)
class SignalDecision:
    timestamp: pd.Timestamp
    signal: str
    crossed: bool
    latest_close: float
    short_sma: float
    long_sma: float
    regime: int


def load_strategy_config(path: Path) -> StrategyConfig:
    raw = yaml.safe_load(path.read_text()) or {}
    config = StrategyConfig(**raw)
    if config.short_window >= config.long_window:
        raise ValueError("short_window must be smaller than long_window.")
    return config


def compute_indicators(
    frame: pd.DataFrame,
    *,
    short_window: int,
    long_window: int,
) -> pd.DataFrame:
    if len(frame) < long_window:
        raise ValueError(f"Need at least {long_window} rows, received {len(frame)}.")

    working = normalize_kline_frame(frame)
    working["short_sma"] = working["close"].rolling(short_window).mean()
    working["long_sma"] = working["close"].rolling(long_window).mean()
    working = working.dropna(subset=["short_sma", "long_sma"]).reset_index(drop=True)
    working["regime"] = (working["short_sma"] > working["long_sma"]).astype(int)
    working["crossover"] = working["regime"].diff().fillna(0).astype(int)
    return working


def evaluate_sma_crossover(
    frame: pd.DataFrame,
    *,
    short_window: int,
    long_window: int,
) -> SignalDecision:
    working = compute_indicators(
        frame,
        short_window=short_window,
        long_window=long_window,
    )
    latest = working.iloc[-1]
    crossover = int(latest["crossover"])
    signal = "HOLD"
    crossed = False
    if crossover > 0:
        signal = "BUY"
        crossed = True
    elif crossover < 0:
        signal = "SELL"
        crossed = True

    return SignalDecision(
        timestamp=pd.Timestamp(latest["time_key"]),
        signal=signal,
        crossed=crossed,
        latest_close=float(latest["close"]),
        short_sma=float(latest["short_sma"]),
        long_sma=float(latest["long_sma"]),
        regime=int(latest["regime"]),
    )

