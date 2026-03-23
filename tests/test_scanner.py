from __future__ import annotations

import pandas as pd
import pytest

from futu_quant.scanner import (
    SnapshotFilter,
    apply_snapshot_filters,
    normalize_snapshot_frame,
    rank_snapshot,
    scan_snapshot,
)


def _sample_snapshot_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "code": ["US.AAPL", "US.MSFT", "US.TSLA", "US.NVDA"],
            "last_price": [190.2, 415.1, 165.3, 920.0],
            "change_rate": [1.3, -0.2, 4.8, 2.1],
            "turnover": [2_300_000, 1_100_000, 3_900_000, 5_500_000],
            "volume": [190_000, 120_000, 410_000, 500_000],
        }
    )


def test_normalize_snapshot_adds_alias_columns() -> None:
    frame = normalize_snapshot_frame(_sample_snapshot_frame())
    assert "price" in frame.columns
    assert "change_pct" in frame.columns
    assert "turnover_value" in frame.columns
    assert "volume_value" in frame.columns


def test_apply_filters_by_price_change_turnover_volume() -> None:
    filters = SnapshotFilter(
        min_price=180,
        min_change_pct=1.0,
        min_turnover=2_000_000,
        min_volume=150_000,
    )
    filtered = apply_snapshot_filters(_sample_snapshot_frame(), filters)
    assert filtered["code"].tolist() == ["US.AAPL", "US.NVDA"]


def test_rank_snapshot_descending_change_pct() -> None:
    ranked = rank_snapshot(_sample_snapshot_frame(), rank_by="change_pct", ascending=False, top_n=3)
    assert ranked["code"].tolist() == ["US.TSLA", "US.NVDA", "US.AAPL"]


def test_scan_snapshot_with_filters_and_turnover_ranking() -> None:
    filters = SnapshotFilter(min_change_pct=1.0)
    scanned = scan_snapshot(
        _sample_snapshot_frame(),
        filters=filters,
        rank_by="turnover_value",
        ascending=False,
        top_n=2,
    )
    assert scanned["code"].tolist() == ["US.NVDA", "US.TSLA"]


def test_rank_snapshot_raises_for_missing_column() -> None:
    frame = pd.DataFrame({"code": ["US.AAPL"], "last_price": [190.2]})
    with pytest.raises(ValueError, match="rank_by"):
        rank_snapshot(frame, rank_by="turnover_value")

