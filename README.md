# Futu Quant Starter

A self-contained quant starter project for the [Futu OpenAPI](https://openapi.futunn.com/futu-api-doc/en/ftapi/init.html). It is built around the same pieces shown in the official docs:

- `OpenQuoteContext` for quotes and historical k-lines
- `OpenSecTradeContext` for trading
- `OpenD` as the local gateway between your strategy and Futu

The project includes:

- a CLI for health checks, snapshots, and historical candles
- portfolio/account inspection commands for balances, positions, orders, and deals
- a multi-symbol snapshot scanner with ranking and filters
- unstructured-data retrieval for SEC filings, HKEX/company announcement pages, and RSS/Atom feeds
- a sample SMA crossover strategy
- a richer long-only backtest path with risk metrics and trade summaries
- `.env`-based OpenD and trading configuration

## Project Layout

```text
futu_quant/
├── config/strategy.example.yaml
├── src/futu_quant/
│   ├── analytics.py
│   ├── alt_data/
│   ├── backtest.py
│   ├── cli.py
│   ├── data.py
│   ├── futu_client.py
│   ├── portfolio.py
│   ├── scanner.py
│   ├── settings.py
│   └── strategy.py
└── tests/
```

## Prerequisites

Follow the official Futu docs for the environment and OpenD setup:

- Environment setup: <https://openapi.futunn.com/futu-api-doc/en/quick/env.html>
- OpenD overview: <https://openapi.futunn.com/futu-api-doc/en/quick/opend-base.html>
- Quick demo: <https://openapi.futunn.com/futu-api-doc/en/quick/demo.html>

In practice that means:

1. Install and launch `OpenD`.
2. Log OpenD into your Futu account.
3. Keep OpenD running while you use this project.
4. If you plan to place orders, enable trading in OpenD and set your unlock password in `.env`.

## Setup

```bash
cd /Users/zenofficial/Documents/quant/futu_quant
cp .env.example .env
uv venv --python 3.11
uv pip install --python .venv/bin/python -e ".[dev]"
```

If you prefer, the repo also contains a local verification environment at `.venv311/`.

## Configuration

Connection and trading settings live in `.env`:

```bash
FUTU_HOST=127.0.0.1
FUTU_PORT=11111
FUTU_TRADE_MARKET=HK
FUTU_SECURITY_FIRM=FUTUSECURITIES
FUTU_TRADE_ENV=SIMULATE
FUTU_UNLOCK_PASSWORD=
SEC_USER_AGENT=Your Name your_email@example.com
```

Strategy parameters live in YAML:

```yaml
name: sma-crossover-demo
symbol: US.AAPL
ktype: K_5M
short_window: 10
long_window: 30
quantity: 100
place_orders: false
```

## CLI Usage

Run a connectivity check against OpenD:

```bash
./.venv/bin/futu-quant doctor
```

Inspect the latest market snapshot for a symbol:

```bash
./.venv/bin/futu-quant snapshot US.AAPL
```

Fetch historical candles and optionally export them:

```bash
./.venv/bin/futu-quant history US.AAPL --ktype K_DAY --bars 200 --out exports/aapl.csv
```

Run the SMA strategy once without placing orders:

```bash
./.venv/bin/futu-quant strategy run --config config/strategy.example.yaml --once
```

Run the SMA strategy in a polling loop:

```bash
./.venv/bin/futu-quant strategy run --config config/strategy.example.yaml
```

Backtest the same strategy over fetched k-lines:

```bash
./.venv/bin/futu-quant strategy backtest --config config/strategy.example.yaml --bars 500
```

Inspect the trade accounts currently exposed by OpenD:

```bash
./.venv/bin/futu-quant portfolio accounts
```

Check balances or positions in the configured trade environment:

```bash
./.venv/bin/futu-quant portfolio balances --trade-env SIMULATE
./.venv/bin/futu-quant portfolio positions --trade-env SIMULATE --market US
```

List open orders or recent deals:

```bash
./.venv/bin/futu-quant portfolio orders --trade-env SIMULATE --market US
./.venv/bin/futu-quant portfolio deals --trade-env REAL --history --start 2026-03-01 --end 2026-03-23
```

Scan a basket of symbols by snapshot momentum or liquidity:

```bash
./.venv/bin/futu-quant scanner snapshot US.AAPL US.MSFT US.NVDA US.TSLA --min-change-pct 1 --rank-by turnover_value --top-n 3
```

Fetch SEC company metadata and recent filings by CIK:

```bash
./.venv/bin/futu-quant alt-data sec company 320193
./.venv/bin/futu-quant alt-data sec filings 320193 --form 10-K --form 10-Q --limit 10
```

Parse HKEX-style announcement pages or a generic company IR page:

```bash
./.venv/bin/futu-quant alt-data hkex announcements "https://www.hkexnews.hk/search/titlesearch.xhtml?lang=en"
./.venv/bin/futu-quant alt-data hkex page "https://example.com/investors/news" --source CompanyIR
```

Fetch an RSS or Atom feed for regulator or IR updates:

```bash
./.venv/bin/futu-quant alt-data feed fetch "https://www.sec.gov/news/pressreleases.rss"
```

## Notes

- `SELL` signals in the sample strategy are treated as an exit for an existing long position.
- Live order placement uses a normal order at the latest close from the fetched k-line data.
- Futu documents current and historical deal queries as live-trading oriented; `portfolio deals` may not work for all simulation environments.
- Futu recommends selecting accounts by `acc_id` when you have multiple trade accounts or simulation accounts available through OpenD.
- For SEC EDGAR access, set a real `SEC_USER_AGENT` with contact information in `.env`, which aligns with SEC API guidance.
- Before enabling `place_orders: true`, verify the exact trade market, account permissions, lot size, and pricing rules for the symbol you trade.
