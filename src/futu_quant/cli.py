from __future__ import annotations

from dataclasses import asdict, is_dataclass
import os
import time
from pathlib import Path

import pandas as pd
import typer
from futu import AuType, KLType, RET_OK

from futu_quant.alt_data.hk_announcements import (
    get_hkex_announcements,
    parse_generic_announcement_html,
    fetch_html as fetch_announcement_html,
)
from futu_quant.alt_data.rss_ir import fetch_and_parse_feed
from futu_quant.alt_data.sec_edgar import EdgarClient
from futu_quant.backtest import run_long_only_backtest
from futu_quant.data import export_frame, fetch_history, fetch_snapshot
from futu_quant.futu_client import (
    ensure_trade_unlocked,
    quote_connection,
    submit_order,
    trade_connection,
)
from futu_quant.portfolio import (
    TradeQueryOptions,
    cancel_order,
    get_account_balances,
    get_deals,
    get_orders,
    get_positions,
    list_accounts,
)
from futu_quant.scanner import SnapshotFilter, scan_snapshot
from futu_quant.settings import load_settings
from futu_quant.strategy import evaluate_sma_crossover, load_strategy_config


app = typer.Typer(help="Starter CLI for a Futu/OpenD quant project.")
strategy_app = typer.Typer(help="Strategy commands.")
portfolio_app = typer.Typer(help="Portfolio, account, and order inspection commands.")
scanner_app = typer.Typer(help="Market scanner commands.")
alt_data_app = typer.Typer(help="Alternative unstructured-data retrieval commands.")
sec_app = typer.Typer(help="SEC EDGAR retrieval commands.")
hkex_app = typer.Typer(help="HKEX and company-announcement retrieval commands.")
feed_app = typer.Typer(help="RSS and Atom feed retrieval commands.")
app.add_typer(strategy_app, name="strategy")
app.add_typer(portfolio_app, name="portfolio")
app.add_typer(scanner_app, name="scanner")
app.add_typer(alt_data_app, name="alt-data")
alt_data_app.add_typer(sec_app, name="sec")
alt_data_app.add_typer(hkex_app, name="hkex")
alt_data_app.add_typer(feed_app, name="feed")


def _echo_frame(frame, *, max_rows: int = 10) -> None:
    if frame.empty:
        typer.echo("No rows returned.")
        return
    typer.echo(frame.head(max_rows).to_string(index=False))


def _visible_frame(frame, preferred_columns: list[str]):
    visible = [column for column in preferred_columns if column in frame.columns]
    return frame[visible] if visible else frame


def _records_to_frame(records: list[object]) -> pd.DataFrame:
    if not records:
        return pd.DataFrame()
    normalized: list[dict] = []
    for record in records:
        if is_dataclass(record):
            normalized.append(asdict(record))
        else:
            normalized.append(dict(record))
    return pd.DataFrame(normalized)


def _trade_query_options(
    trade_env: str | None,
    *,
    acc_id: int,
    acc_index: int,
    market: str,
    refresh_cache: bool,
) -> TradeQueryOptions:
    settings = load_settings()
    return TradeQueryOptions(
        trade_env=(trade_env or settings.trade_env).upper(),
        acc_id=acc_id,
        acc_index=acc_index,
        market=market.upper(),
        refresh_cache=refresh_cache,
    )


def _edgar_client() -> EdgarClient:
    user_agent = os.getenv("SEC_USER_AGENT")
    if user_agent:
        return EdgarClient(user_agent=user_agent)
    return EdgarClient()


@app.command()
def doctor() -> None:
    """Check whether OpenD is reachable and report global state."""
    settings = load_settings()
    with quote_connection(settings) as quote_context:
        ret, payload = quote_context.get_global_state()
        if ret != RET_OK:
            typer.echo(f"OpenD health check failed: {payload}", err=True)
            raise typer.Exit(code=1)

    typer.echo("OpenD connection OK")
    typer.echo(f"host={settings.host} port={settings.port} trade_market={settings.trade_market}")
    for field in ["qot_logined", "trd_logined", "ready", "server_ver", "program_status_type"]:
        if field in payload:
            typer.echo(f"{field}={payload[field][0]}")


@app.command()
def snapshot(symbol: str) -> None:
    """Fetch a live market snapshot for a single symbol."""
    settings = load_settings()
    with quote_connection(settings) as quote_context:
        frame = fetch_snapshot(quote_context, [symbol])

    preferred_columns = [
        "code",
        "update_time",
        "last_price",
        "open_price",
        "high_price",
        "low_price",
        "volume",
        "turnover",
    ]
    _echo_frame(_visible_frame(frame, preferred_columns))


@scanner_app.command("snapshot")
def scanner_snapshot(
    symbols: list[str] = typer.Argument(..., help="One or more symbols, for example US.AAPL US.MSFT."),
    rank_by: str = typer.Option("change_pct", help="Column to rank by after normalization."),
    ascending: bool = typer.Option(False, help="Rank smallest values first instead of largest."),
    top_n: int | None = typer.Option(20, min=1, help="Maximum number of rows to return."),
    min_price: float | None = typer.Option(None, help="Minimum latest price."),
    max_price: float | None = typer.Option(None, help="Maximum latest price."),
    min_change_pct: float | None = typer.Option(None, help="Minimum percent change."),
    max_change_pct: float | None = typer.Option(None, help="Maximum percent change."),
    min_turnover: float | None = typer.Option(None, help="Minimum turnover."),
    max_turnover: float | None = typer.Option(None, help="Maximum turnover."),
    min_volume: float | None = typer.Option(None, help="Minimum volume."),
    max_volume: float | None = typer.Option(None, help="Maximum volume."),
) -> None:
    """Fetch snapshots for a list of symbols, then filter and rank them."""
    settings = load_settings()
    filters = SnapshotFilter(
        min_price=min_price,
        max_price=max_price,
        min_change_pct=min_change_pct,
        max_change_pct=max_change_pct,
        min_turnover=min_turnover,
        max_turnover=max_turnover,
        min_volume=min_volume,
        max_volume=max_volume,
    )
    with quote_connection(settings) as quote_context:
        frame = fetch_snapshot(quote_context, symbols)

    scanned = scan_snapshot(
        frame,
        filters=filters,
        rank_by=rank_by,
        ascending=ascending,
        top_n=top_n,
    )

    preferred_columns = [
        "code",
        "update_time",
        "price",
        "change_pct",
        "turnover_value",
        "volume_value",
        rank_by,
    ]
    _echo_frame(_visible_frame(scanned, preferred_columns), max_rows=100)


@app.command()
def history(
    symbol: str,
    ktype: str = typer.Option(KLType.K_DAY, help="K-line type, for example K_DAY or K_5M."),
    autype: str = typer.Option(AuType.QFQ, help="Adjustment type, for example QFQ."),
    bars: int = typer.Option(250, min=1, help="Maximum number of bars to fetch."),
    start: str | None = typer.Option(None, help="Inclusive start date, for example 2024-01-01."),
    end: str | None = typer.Option(None, help="Inclusive end date, for example 2024-12-31."),
    session: str = typer.Option("N/A", help="Session setting used by Futu for supported markets."),
    out: Path | None = typer.Option(None, help="Optional CSV output path."),
) -> None:
    """Fetch historical candles from OpenD."""
    settings = load_settings()
    with quote_connection(settings) as quote_context:
        frame = fetch_history(
            quote_context,
            code=symbol,
            start=start,
            end=end,
            ktype=ktype,
            autype=autype,
            max_count=bars,
            session=session,
        )

    _echo_frame(frame.tail(10))
    if out is not None:
        export_frame(frame, out)
        typer.echo(f"Saved CSV to {out}")


@sec_app.command("company")
def alt_data_sec_company(cik: str) -> None:
    """Fetch SEC company metadata for a CIK."""
    client = _edgar_client()
    metadata = client.get_company_metadata(cik)
    frame = pd.DataFrame([asdict(metadata)])
    preferred_columns = ["cik", "name", "entity_type", "sic", "sic_description", "tickers", "exchanges"]
    _echo_frame(_visible_frame(frame, preferred_columns), max_rows=20)


@sec_app.command("filings")
def alt_data_sec_filings(
    cik: str,
    form: list[str] = typer.Option(["10-K", "10-Q", "8-K"], "--form", help="Repeat to include multiple forms."),
    limit: int = typer.Option(20, min=1, help="Maximum number of filings to return."),
) -> None:
    """Fetch recent SEC filings for a company CIK."""
    client = _edgar_client()
    frame = client.get_recent_filings(cik, forms=tuple(form), limit=limit)
    preferred_columns = [
        "form",
        "filingDate",
        "reportDate",
        "accessionNumber",
        "primaryDocument",
        "primaryDocDescription",
        "filing_url",
    ]
    _echo_frame(_visible_frame(frame, preferred_columns), max_rows=100)


@hkex_app.command("announcements")
def alt_data_hkex_announcements(
    url: str,
) -> None:
    """Fetch and parse HKEX-style announcement/report links from a page."""
    records = get_hkex_announcements(url)
    frame = _records_to_frame(records)
    preferred_columns = [
        "stock_code",
        "issuer",
        "title",
        "announcement_date",
        "category",
        "url",
        "attachment_url",
    ]
    _echo_frame(_visible_frame(frame, preferred_columns), max_rows=100)


@hkex_app.command("page")
def alt_data_company_page(
    url: str,
    source: str = typer.Option("CompanyIR", help="Source label for normalized records."),
) -> None:
    """Fetch a generic company IR/news page and extract announcement-like links."""
    html = fetch_announcement_html(url)
    records = parse_generic_announcement_html(html, source=source, base_url=url)
    frame = _records_to_frame(records)
    preferred_columns = [
        "source",
        "title",
        "announcement_date",
        "category",
        "url",
        "attachment_url",
    ]
    _echo_frame(_visible_frame(frame, preferred_columns), max_rows=100)


@feed_app.command("fetch")
def alt_data_feed_fetch(
    url: str,
    limit: int | None = typer.Option(20, min=1, help="Maximum number of feed items to return."),
) -> None:
    """Fetch and parse an RSS or Atom feed."""
    feed = fetch_and_parse_feed(url, limit=limit)
    frame = _records_to_frame(list(feed.items))
    preferred_columns = [
        "published_at",
        "updated_at",
        "title",
        "categories",
        "link",
        "source_feed_title",
        "source_feed_url",
    ]
    typer.echo(f"feed_title={feed.title}")
    typer.echo(f"feed_link={feed.link}")
    typer.echo(f"feed_updated_at={feed.updated_at}")
    _echo_frame(_visible_frame(frame, preferred_columns), max_rows=100)


@portfolio_app.command("accounts")
def portfolio_accounts() -> None:
    """List accounts exposed by the current OpenD trade session."""
    settings = load_settings()
    with trade_connection(settings) as trade_context:
        frame = list_accounts(trade_context)
    preferred_columns = [
        "acc_id",
        "trd_env",
        "acc_type",
        "card_num",
        "security_firm",
        "sim_acc_type",
    ]
    _echo_frame(_visible_frame(frame, preferred_columns), max_rows=50)


@portfolio_app.command("balances")
def portfolio_balances(
    trade_env: str | None = typer.Option(None, help="SIMULATE or REAL. Defaults to FUTU_TRADE_ENV."),
    acc_id: int = typer.Option(0, help="Explicit account id when needed."),
    acc_index: int = typer.Option(0, help="Account index from get_acc_list."),
    currency: str = typer.Option("HKD", help="Balance currency passed to Futu."),
    asset_category: str = typer.Option("N/A", help="Asset category filter accepted by Futu."),
    refresh_cache: bool = typer.Option(False, help="Refresh the trade-side cache before querying."),
) -> None:
    """Show account fund and balance information."""
    settings = load_settings()
    options = _trade_query_options(
        trade_env,
        acc_id=acc_id,
        acc_index=acc_index,
        market="N/A",
        refresh_cache=refresh_cache,
    )
    with trade_connection(settings) as trade_context:
        frame = get_account_balances(
            trade_context,
            options=options,
            currency=currency.upper(),
            asset_category=asset_category.upper(),
        )
    preferred_columns = [
        "power",
        "max_power_short",
        "net_cash_power",
        "total_assets",
        "cash",
        "market_val",
        "frozen_cash",
        "currency",
    ]
    _echo_frame(_visible_frame(frame, preferred_columns), max_rows=20)


@portfolio_app.command("positions")
def portfolio_positions(
    trade_env: str | None = typer.Option(None, help="SIMULATE or REAL. Defaults to FUTU_TRADE_ENV."),
    acc_id: int = typer.Option(0, help="Explicit account id when needed."),
    acc_index: int = typer.Option(0, help="Account index from get_acc_list."),
    code: str = typer.Option("", help="Optional symbol filter, for example US.AAPL."),
    market: str = typer.Option("N/A", help="Position market filter, for example US or HK."),
    pl_ratio_min: float | None = typer.Option(None, help="Minimum profit/loss ratio filter."),
    pl_ratio_max: float | None = typer.Option(None, help="Maximum profit/loss ratio filter."),
    asset_category: str = typer.Option("N/A", help="Asset category filter accepted by Futu."),
    refresh_cache: bool = typer.Option(False, help="Refresh the trade-side cache before querying."),
) -> None:
    """List current positions."""
    settings = load_settings()
    options = _trade_query_options(
        trade_env,
        acc_id=acc_id,
        acc_index=acc_index,
        market=market,
        refresh_cache=refresh_cache,
    )
    with trade_connection(settings) as trade_context:
        frame = get_positions(
            trade_context,
            options=options,
            code=code,
            pl_ratio_min=pl_ratio_min,
            pl_ratio_max=pl_ratio_max,
            asset_category=asset_category.upper(),
        )
    preferred_columns = [
        "code",
        "stock_name",
        "qty",
        "can_sell_qty",
        "cost_price",
        "nominal_price",
        "market_val",
        "pl_ratio",
        "pl_val",
    ]
    _echo_frame(_visible_frame(frame, preferred_columns), max_rows=100)


@portfolio_app.command("orders")
def portfolio_orders(
    trade_env: str | None = typer.Option(None, help="SIMULATE or REAL. Defaults to FUTU_TRADE_ENV."),
    acc_id: int = typer.Option(0, help="Explicit account id when needed."),
    acc_index: int = typer.Option(0, help="Account index from get_acc_list."),
    code: str = typer.Option("", help="Optional symbol filter."),
    market: str = typer.Option("N/A", help="Order market filter, for example US or HK."),
    start: str = typer.Option("", help="Start date for order query, for example 2024-01-01."),
    end: str = typer.Option("", help="End date for order query, for example 2024-01-31."),
    history: bool = typer.Option(False, help="Use historical order query instead of open orders."),
    refresh_cache: bool = typer.Option(False, help="Refresh the trade-side cache before querying."),
) -> None:
    """List active or historical orders."""
    settings = load_settings()
    options = _trade_query_options(
        trade_env,
        acc_id=acc_id,
        acc_index=acc_index,
        market=market,
        refresh_cache=refresh_cache,
    )
    with trade_connection(settings) as trade_context:
        frame = get_orders(
            trade_context,
            options=options,
            history=history,
            code=code,
            start=start,
            end=end,
        )
    preferred_columns = [
        "order_id",
        "code",
        "stock_name",
        "trd_side",
        "order_type",
        "order_status",
        "qty",
        "dealt_qty",
        "price",
        "create_time",
        "updated_time",
    ]
    _echo_frame(_visible_frame(frame, preferred_columns), max_rows=100)


@portfolio_app.command("deals")
def portfolio_deals(
    trade_env: str | None = typer.Option(None, help="SIMULATE or REAL. Defaults to FUTU_TRADE_ENV."),
    acc_id: int = typer.Option(0, help="Explicit account id when needed."),
    acc_index: int = typer.Option(0, help="Account index from get_acc_list."),
    code: str = typer.Option("", help="Optional symbol filter."),
    market: str = typer.Option("N/A", help="Deal market filter, for example US or HK."),
    start: str = typer.Option("", help="Start date for deal query, for example 2024-01-01."),
    end: str = typer.Option("", help="End date for deal query, for example 2024-01-31."),
    history: bool = typer.Option(False, help="Use historical deal query instead of live deals."),
    refresh_cache: bool = typer.Option(False, help="Refresh the trade-side cache before querying."),
) -> None:
    """List recent or historical fills."""
    settings = load_settings()
    options = _trade_query_options(
        trade_env,
        acc_id=acc_id,
        acc_index=acc_index,
        market=market,
        refresh_cache=refresh_cache,
    )
    with trade_connection(settings) as trade_context:
        frame = get_deals(
            trade_context,
            options=options,
            history=history,
            code=code,
            start=start,
            end=end,
        )
    preferred_columns = [
        "deal_id",
        "order_id",
        "code",
        "stock_name",
        "trd_side",
        "qty",
        "price",
        "create_time",
    ]
    _echo_frame(_visible_frame(frame, preferred_columns), max_rows=100)


@portfolio_app.command("cancel-order")
def portfolio_cancel_order(
    order_id: str,
    trade_env: str | None = typer.Option(None, help="SIMULATE or REAL. Defaults to FUTU_TRADE_ENV."),
    acc_id: int = typer.Option(0, help="Explicit account id when needed."),
    acc_index: int = typer.Option(0, help="Account index from get_acc_list."),
) -> None:
    """Cancel an existing order by order id."""
    settings = load_settings()
    options = _trade_query_options(
        trade_env,
        acc_id=acc_id,
        acc_index=acc_index,
        market="N/A",
        refresh_cache=False,
    )
    with trade_connection(settings) as trade_context:
        ensure_trade_unlocked(trade_context, settings)
        frame = cancel_order(trade_context, order_id=order_id, options=options)
    _echo_frame(frame, max_rows=20)


@strategy_app.command("run")
def strategy_run(
    config: Path = typer.Option(..., exists=True, dir_okay=False, readable=True),
    once: bool = typer.Option(False, help="Evaluate a single cycle and exit."),
) -> None:
    """Run the sample SMA crossover strategy."""
    settings = load_settings()
    strategy_config = load_strategy_config(config)
    last_signal_key: tuple[str, str] | None = None

    with quote_connection(settings) as quote_context:
        while True:
            frame = fetch_history(
                quote_context,
                code=strategy_config.symbol,
                ktype=strategy_config.ktype,
                autype=strategy_config.autype,
                max_count=strategy_config.history_bars,
                session=strategy_config.session,
            )
            decision = evaluate_sma_crossover(
                frame,
                short_window=strategy_config.short_window,
                long_window=strategy_config.long_window,
            )

            typer.echo(
                " | ".join(
                    [
                        f"time={decision.timestamp}",
                        f"signal={decision.signal}",
                        f"close={decision.latest_close:.4f}",
                        f"short_sma={decision.short_sma:.4f}",
                        f"long_sma={decision.long_sma:.4f}",
                        f"regime={decision.regime}",
                    ]
                )
            )

            signal_key = (decision.timestamp.isoformat(), decision.signal)
            should_order = (
                decision.crossed
                and strategy_config.place_orders
                and decision.signal in {"BUY", "SELL"}
                and signal_key != last_signal_key
            )

            if should_order:
                with trade_connection(settings) as trade_context:
                    ensure_trade_unlocked(trade_context, settings)
                    order_result = submit_order(
                        trade_context,
                        code=strategy_config.symbol,
                        side=decision.signal,
                        quantity=strategy_config.quantity,
                        price=round(decision.latest_close, 4),
                        trade_env=strategy_config.trade_env,
                        remark=f"{strategy_config.name}:{decision.signal}",
                    )
                typer.echo("Order submitted:")
                _echo_frame(order_result)
                last_signal_key = signal_key

            if once:
                break

            time.sleep(strategy_config.poll_interval_seconds)


@strategy_app.command("backtest")
def strategy_backtest(
    config: Path = typer.Option(..., exists=True, dir_okay=False, readable=True),
    bars: int = typer.Option(500, min=1, help="Number of bars to fetch for the backtest."),
    start: str | None = typer.Option(None, help="Inclusive start date."),
    end: str | None = typer.Option(None, help="Inclusive end date."),
    out: Path | None = typer.Option(None, help="Optional CSV output path for the equity curve."),
) -> None:
    """Backtest the SMA strategy on historical data fetched through OpenD."""
    settings = load_settings()
    strategy_config = load_strategy_config(config)

    with quote_connection(settings) as quote_context:
        frame = fetch_history(
            quote_context,
            code=strategy_config.symbol,
            start=start,
            end=end,
            ktype=strategy_config.ktype,
            autype=strategy_config.autype,
            max_count=bars,
            session=strategy_config.session,
        )

    result = run_long_only_backtest(
        frame,
        short_window=strategy_config.short_window,
        long_window=strategy_config.long_window,
    )

    typer.echo(f"symbol={strategy_config.symbol}")
    typer.echo(f"total_return={result.total_return:.2%}")
    typer.echo(f"buy_and_hold_return={result.buy_and_hold_return:.2%}")
    typer.echo(f"annualized_return={result.annualized_return:.2%}")
    typer.echo(f"annualized_volatility={result.annualized_volatility:.2%}")
    typer.echo(f"sharpe_ratio={result.sharpe_ratio:.2f}")
    typer.echo(f"sortino_ratio={result.sortino_ratio:.2f}")
    typer.echo(f"calmar_ratio={result.calmar_ratio:.2f}")
    typer.echo(f"max_drawdown={result.max_drawdown:.2%}")
    typer.echo(f"exposure_ratio={result.exposure_ratio:.2%}")
    typer.echo(f"trade_count={result.trade_count}")
    typer.echo(f"completed_trades={result.trade_summary.completed_trades}")
    typer.echo(f"win_rate={result.trade_summary.win_rate:.2%}")
    typer.echo(f"profit_factor={result.trade_summary.profit_factor:.2f}")
    typer.echo(f"cumulative_trade_return={result.trade_summary.cumulative_trade_return:.2%}")

    if out is not None:
        export_frame(result.equity_curve, out)
        typer.echo(f"Saved equity curve to {out}")
