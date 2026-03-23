from __future__ import annotations

import pandas as pd
import pytest

from futu_quant.portfolio import TradeQueryOptions, get_orders, get_positions, list_accounts


class FakeTradeContext:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def get_acc_list(self):
        self.calls.append(("get_acc_list", {}))
        return 0, pd.DataFrame([{"acc_id": 1, "trd_env": "SIMULATE"}])

    def position_list_query(self, **kwargs):
        self.calls.append(("position_list_query", kwargs))
        return 0, pd.DataFrame([{"code": "US.AAPL", "qty": 10}])

    def order_list_query(self, **kwargs):
        self.calls.append(("order_list_query", kwargs))
        return 0, pd.DataFrame([{"order_id": "abc", "code": "US.AAPL"}])

    def history_order_list_query(self, **kwargs):
        self.calls.append(("history_order_list_query", kwargs))
        return 0, pd.DataFrame([{"order_id": "old", "code": "US.AAPL"}])


def test_list_accounts_returns_frame() -> None:
    trade_context = FakeTradeContext()
    frame = list_accounts(trade_context)
    assert list(frame["acc_id"]) == [1]
    assert trade_context.calls[0][0] == "get_acc_list"


def test_get_positions_passes_query_options() -> None:
    trade_context = FakeTradeContext()
    options = TradeQueryOptions(trade_env="SIMULATE", acc_id=7, acc_index=2, market="US", refresh_cache=True)
    frame = get_positions(trade_context, options=options, code="US.AAPL")
    assert frame.iloc[0]["code"] == "US.AAPL"
    _, kwargs = trade_context.calls[-1]
    assert kwargs["trd_env"] == "SIMULATE"
    assert kwargs["acc_id"] == 7
    assert kwargs["acc_index"] == 2
    assert kwargs["position_market"] == "US"
    assert kwargs["refresh_cache"] is True


def test_get_orders_can_switch_to_history() -> None:
    trade_context = FakeTradeContext()
    options = TradeQueryOptions(trade_env="SIMULATE")
    frame = get_orders(trade_context, options=options, history=True, start="2024-01-01", end="2024-01-31")
    assert frame.iloc[0]["order_id"] == "old"
    assert trade_context.calls[-1][0] == "history_order_list_query"

