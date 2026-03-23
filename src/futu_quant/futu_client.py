from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from futu import OpenQuoteContext, OpenSecTradeContext, OrderType, RET_OK, TrdSide

from futu_quant.settings import FutuSettings


@contextmanager
def quote_connection(settings: FutuSettings) -> Iterator[OpenQuoteContext]:
    context = OpenQuoteContext(
        host=settings.host,
        port=settings.port,
        is_encrypt=settings.encrypt,
    )
    try:
        yield context
    finally:
        context.close()


@contextmanager
def trade_connection(settings: FutuSettings) -> Iterator[OpenSecTradeContext]:
    context = OpenSecTradeContext(
        filter_trdmarket=settings.trade_market,
        host=settings.host,
        port=settings.port,
        is_encrypt=settings.encrypt,
        security_firm=settings.security_firm,
    )
    try:
        yield context
    finally:
        context.close()


def ensure_trade_unlocked(context: OpenSecTradeContext, settings: FutuSettings) -> None:
    if not settings.trade_password:
        raise RuntimeError("FUTU_UNLOCK_PASSWORD is required before placing orders.")

    ret, payload = context.unlock_trade(password=settings.trade_password)
    if ret != RET_OK:
        raise RuntimeError(f"Trade unlock failed: {payload}")


def submit_order(
    context: OpenSecTradeContext,
    *,
    code: str,
    side: str,
    quantity: float,
    price: float,
    trade_env: str,
    remark: str | None = None,
) -> object:
    trade_side = TrdSide.BUY if side == "BUY" else TrdSide.SELL
    ret, payload = context.place_order(
        price=price,
        qty=quantity,
        code=code,
        trd_side=trade_side,
        order_type=OrderType.NORMAL,
        trd_env=trade_env,
        remark=remark,
    )
    if ret != RET_OK:
        raise RuntimeError(f"Order submission failed: {payload}")
    return payload

