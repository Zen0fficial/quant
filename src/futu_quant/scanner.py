from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(slots=True)
class SnapshotFilter:
    min_price: float | None = None
    max_price: float | None = None
    min_change_pct: float | None = None
    max_change_pct: float | None = None
    min_turnover: float | None = None
    max_turnover: float | None = None
    min_volume: float | None = None
    max_volume: float | None = None


def _first_existing_column(frame: pd.DataFrame, candidates: list[str]) -> str | None:
    for name in candidates:
        if name in frame.columns:
            return name
    return None


def _coerce_numeric(frame: pd.DataFrame, column_name: str) -> pd.Series:
    return pd.to_numeric(frame[column_name], errors="coerce")


def _validate_rank_column(frame: pd.DataFrame, rank_by: str) -> None:
    if rank_by not in frame.columns:
        raise ValueError(
            f"rank_by='{rank_by}' is missing from snapshot columns: {sorted(frame.columns.tolist())}"
        )


def normalize_snapshot_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """
    Normalize snapshot payload into a DataFrame with stable convenience aliases.
    This keeps source columns intact while adding:
    - price: last traded/close-like price
    - change_pct: percentage move if available
    - turnover_value: turnover/notional value
    - volume_value: traded volume
    """
    normalized = frame.copy()

    price_column = _first_existing_column(normalized, ["last_price", "close_price", "cur_price"])
    change_column = _first_existing_column(normalized, ["change_rate", "change_ratio", "pct_chg"])
    turnover_column = _first_existing_column(normalized, ["turnover", "turnover_rate"])
    volume_column = _first_existing_column(normalized, ["volume", "trade_volume"])

    if price_column:
        normalized["price"] = _coerce_numeric(normalized, price_column)
    if change_column:
        normalized["change_pct"] = _coerce_numeric(normalized, change_column)
    if turnover_column:
        normalized["turnover_value"] = _coerce_numeric(normalized, turnover_column)
    if volume_column:
        normalized["volume_value"] = _coerce_numeric(normalized, volume_column)

    return normalized


def apply_snapshot_filters(frame: pd.DataFrame, filters: SnapshotFilter) -> pd.DataFrame:
    normalized = normalize_snapshot_frame(frame)
    mask = pd.Series(True, index=normalized.index)

    if filters.min_price is not None:
        if "price" not in normalized.columns:
            raise ValueError("Cannot filter by min_price because no price column exists in snapshot.")
        mask &= normalized["price"] >= filters.min_price
    if filters.max_price is not None:
        if "price" not in normalized.columns:
            raise ValueError("Cannot filter by max_price because no price column exists in snapshot.")
        mask &= normalized["price"] <= filters.max_price

    if filters.min_change_pct is not None:
        if "change_pct" not in normalized.columns:
            raise ValueError(
                "Cannot filter by min_change_pct because no change percentage column exists."
            )
        mask &= normalized["change_pct"] >= filters.min_change_pct
    if filters.max_change_pct is not None:
        if "change_pct" not in normalized.columns:
            raise ValueError(
                "Cannot filter by max_change_pct because no change percentage column exists."
            )
        mask &= normalized["change_pct"] <= filters.max_change_pct

    if filters.min_turnover is not None:
        if "turnover_value" not in normalized.columns:
            raise ValueError("Cannot filter by min_turnover because no turnover column exists.")
        mask &= normalized["turnover_value"] >= filters.min_turnover
    if filters.max_turnover is not None:
        if "turnover_value" not in normalized.columns:
            raise ValueError("Cannot filter by max_turnover because no turnover column exists.")
        mask &= normalized["turnover_value"] <= filters.max_turnover

    if filters.min_volume is not None:
        if "volume_value" not in normalized.columns:
            raise ValueError("Cannot filter by min_volume because no volume column exists.")
        mask &= normalized["volume_value"] >= filters.min_volume
    if filters.max_volume is not None:
        if "volume_value" not in normalized.columns:
            raise ValueError("Cannot filter by max_volume because no volume column exists.")
        mask &= normalized["volume_value"] <= filters.max_volume

    return normalized.loc[mask].reset_index(drop=True)


def rank_snapshot(
    frame: pd.DataFrame,
    *,
    rank_by: str = "change_pct",
    ascending: bool = False,
    top_n: int | None = 20,
) -> pd.DataFrame:
    normalized = normalize_snapshot_frame(frame)
    _validate_rank_column(normalized, rank_by)
    ranked = normalized.sort_values(by=rank_by, ascending=ascending, na_position="last")
    if top_n is not None:
        return ranked.head(top_n).reset_index(drop=True)
    return ranked.reset_index(drop=True)


def scan_snapshot(
    frame: pd.DataFrame,
    *,
    filters: SnapshotFilter | None = None,
    rank_by: str = "change_pct",
    ascending: bool = False,
    top_n: int | None = 20,
) -> pd.DataFrame:
    working = frame
    if filters is not None:
        working = apply_snapshot_filters(working, filters)
    return rank_snapshot(working, rank_by=rank_by, ascending=ascending, top_n=top_n)

