from __future__ import annotations

from pathlib import Path

import pandas as pd
from futu import AuType, KLType, RET_OK


def normalize_kline_frame(frame: pd.DataFrame) -> pd.DataFrame:
    normalized = frame.copy()
    if "time_key" in normalized.columns:
        normalized["time_key"] = pd.to_datetime(normalized["time_key"])
    if "close" in normalized.columns:
        normalized["close"] = pd.to_numeric(normalized["close"], errors="coerce")
    return normalized.sort_values("time_key").reset_index(drop=True)


def fetch_history(
    quote_context,
    *,
    code: str,
    start: str | None = None,
    end: str | None = None,
    ktype: str = KLType.K_DAY,
    autype: str = AuType.QFQ,
    max_count: int = 250,
    session: str = "N/A",
) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    remaining = max_count
    page_req_key = None

    while remaining > 0:
        batch_size = min(remaining, 1000)
        ret, payload, page_req_key = quote_context.request_history_kline(
            code=code,
            start=start,
            end=end,
            ktype=ktype,
            autype=autype,
            max_count=batch_size,
            page_req_key=page_req_key,
            session=session,
        )
        if ret != RET_OK:
            raise RuntimeError(f"History request failed: {payload}")

        if payload.empty:
            break

        frames.append(payload)
        remaining -= len(payload)
        if page_req_key is None:
            break

    if not frames:
        return pd.DataFrame()

    merged = pd.concat(frames, ignore_index=True).drop_duplicates(subset=["time_key"])
    return normalize_kline_frame(merged)


def fetch_snapshot(quote_context, codes: list[str]) -> pd.DataFrame:
    ret, payload = quote_context.get_market_snapshot(codes)
    if ret != RET_OK:
        raise RuntimeError(f"Snapshot request failed: {payload}")
    return payload


def export_frame(frame: pd.DataFrame, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output_path, index=False)

