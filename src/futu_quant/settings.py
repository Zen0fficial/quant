from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = PROJECT_ROOT / ".env"
load_dotenv(ENV_PATH)


def _optional_bool(value: str | None) -> bool | None:
    if value is None or value == "":
        return None
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(slots=True)
class FutuSettings:
    host: str
    port: int
    encrypt: bool | None
    trade_market: str
    security_firm: str
    trade_password: str | None
    trade_env: str


def load_settings() -> FutuSettings:
    return FutuSettings(
        host=os.getenv("FUTU_HOST", "127.0.0.1"),
        port=int(os.getenv("FUTU_PORT", "11111")),
        encrypt=_optional_bool(os.getenv("FUTU_OPEN_D_ENCRYPT")),
        trade_market=os.getenv("FUTU_TRADE_MARKET", "HK").upper(),
        security_firm=os.getenv("FUTU_SECURITY_FIRM", "FUTUSECURITIES").upper(),
        trade_password=os.getenv("FUTU_UNLOCK_PASSWORD") or None,
        trade_env=os.getenv("FUTU_TRADE_ENV", "SIMULATE").upper(),
    )

