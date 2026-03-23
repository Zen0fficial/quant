from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from futu import ModifyOrderOp, RET_OK


@dataclass(slots=True)
class TradeQueryOptions:
    trade_env: str
    acc_id: int = 0
    acc_index: int = 0
    market: str = "N/A"
    refresh_cache: bool = False


def _unwrap_frame(response) -> pd.DataFrame:
    ret, payload = response
    if ret != RET_OK:
        raise RuntimeError(str(payload))
    return payload


def list_accounts(trade_context) -> pd.DataFrame:
    return _unwrap_frame(trade_context.get_acc_list())


def get_account_balances(
    trade_context,
    *,
    options: TradeQueryOptions,
    currency: str = "HKD",
    asset_category: str = "N/A",
) -> pd.DataFrame:
    return _unwrap_frame(
        trade_context.accinfo_query(
            trd_env=options.trade_env,
            acc_id=options.acc_id,
            acc_index=options.acc_index,
            refresh_cache=options.refresh_cache,
            currency=currency,
            asset_category=asset_category,
        )
    )


def get_positions(
    trade_context,
    *,
    options: TradeQueryOptions,
    code: str = "",
    pl_ratio_min: float | None = None,
    pl_ratio_max: float | None = None,
    asset_category: str = "N/A",
) -> pd.DataFrame:
    return _unwrap_frame(
        trade_context.position_list_query(
            code=code,
            pl_ratio_min=pl_ratio_min,
            pl_ratio_max=pl_ratio_max,
            trd_env=options.trade_env,
            acc_id=options.acc_id,
            acc_index=options.acc_index,
            refresh_cache=options.refresh_cache,
            position_market=options.market,
            asset_category=asset_category,
        )
    )


def get_orders(
    trade_context,
    *,
    options: TradeQueryOptions,
    history: bool = False,
    code: str = "",
    start: str = "",
    end: str = "",
) -> pd.DataFrame:
    if history:
        return _unwrap_frame(
            trade_context.history_order_list_query(
                code=code,
                start=start,
                end=end,
                trd_env=options.trade_env,
                acc_id=options.acc_id,
                acc_index=options.acc_index,
                order_market=options.market,
            )
        )
    return _unwrap_frame(
        trade_context.order_list_query(
            code=code,
            start=start,
            end=end,
            trd_env=options.trade_env,
            acc_id=options.acc_id,
            acc_index=options.acc_index,
            refresh_cache=options.refresh_cache,
            order_market=options.market,
        )
    )


def get_deals(
    trade_context,
    *,
    options: TradeQueryOptions,
    history: bool = False,
    code: str = "",
    start: str = "",
    end: str = "",
) -> pd.DataFrame:
    if history:
        return _unwrap_frame(
            trade_context.history_deal_list_query(
                code=code,
                start=start,
                end=end,
                trd_env=options.trade_env,
                acc_id=options.acc_id,
                acc_index=options.acc_index,
                deal_market=options.market,
            )
        )
    return _unwrap_frame(
        trade_context.deal_list_query(
            code=code,
            trd_env=options.trade_env,
            acc_id=options.acc_id,
            acc_index=options.acc_index,
            refresh_cache=options.refresh_cache,
            deal_market=options.market,
        )
    )


def cancel_order(
    trade_context,
    *,
    order_id: str,
    options: TradeQueryOptions,
    qty: float = 0,
    price: float = 0,
) -> pd.DataFrame:
    return _unwrap_frame(
        trade_context.modify_order(
            modify_order_op=ModifyOrderOp.CANCEL,
            order_id=order_id,
            qty=qty,
            price=price,
            trd_env=options.trade_env,
            acc_id=options.acc_id,
            acc_index=options.acc_index,
        )
    )

