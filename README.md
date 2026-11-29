# India Smart Money Pro

A private Streamlit research terminal for NIFTY 50 and BANKNIFTY with separate **Live Market**, **Backtest & Replay**, and **FII / DII History** workspaces.

## Important data boundaries

- Live Market currently fetches authenticated Upstox V3 REST quote snapshots on demand. It is not a continuous WebSocket tick terminal in this starter release.
- Historical OHLCV/OI candles are fetched through Upstox Historical Candle V3.
- NSE participant-wise FII/PRO/CLIENT reports and cash-market FII/DII reports are imported by uploading official CSV/XLSX files. This release does not scrape NSE pages or invent participant data.
- Candle-derived delta is explicitly labelled a proxy. True footprint/CVD requires historical trade-by-trade data and reliable aggressor-side classification.
- Historical order-book replay and actual liquidation feeds are not included. India does not expose a consolidated public live liquidation feed equivalent to crypto liquidation aggregators.
- The EMA crossover backtest is an example research strategy, not investment advice. Validate costs, fills, expiry handling and data quality before using results.

## Run locally

1. Install Python 3.10 or newer.
2. Download/extract this repository.
3. Create a virtual environment:
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   # macOS/Linux:
   source .venv/bin/activate
   ```
4. Install packages:
   ```bash
   pip install -r requirements.txt
   ```
5. Run:
   ```bash
   streamlit run app.py
   ```
6. In the Live Market or Backtest section, expand **Connect Upstox** and paste a valid access token. The token is held only in the Streamlit session.

## Deploy to GitHub / Streamlit Community Cloud

1. Create a private GitHub repository.
2. Upload the project files (never upload `.env`, access tokens, or `secrets.toml`).
3. Connect the repository to Streamlit Community Cloud.
4. Set the main file path to `app.py`.
5. Add dependencies from `requirements.txt`.
6. For hosted deployment, use Streamlit Secrets for credentials only after reviewing the security model. Do not hardcode or commit tokens.

## Upstox instrument keys

Default keys are prefilled for NIFTY 50 and BANKNIFTY index. Verify them against the latest Upstox instrument master. For executable order-book depth, select the relevant futures or option contract instrument key rather than the calculated spot index.

## Historical API constraints

Upstox Historical Candle V3:
- Minute/hour history available from January 2022.
- 1–15 minute requests are limited to one month per request.
- Intervals above 15 minutes (and hours) are limited to one quarter per request.
- Expired derivatives availability depends on the broker's product entitlement and historical instrument support.

## CSV format

Required columns:
`timestamp,open,high,low,close,volume`

Optional:
`oi`

## Current release scope

Included:
- Upstox quote snapshot retrieval
- Upstox V3 historical candles
- Candlestick chart with EMA and approximate candle VWAP
- EMA crossover long-only backtest
- Equity curve, P&L, win rate, drawdown, trade log and CSV export
- NSE report upload/inspection
- FII / DII / PRO / CLIENT index-option aggregate positioning parser, net call/put exposure and comparison across uploaded reports

Next engineering milestones:
- Upstox Market Data Feed V3 WebSocket streaming with protobuf decoding
- Contract master / expiry selector and option-chain workflow
- FII/DII report parser adapters with source-layout validation
- Trade-level footprint and CVD only where licensed data is available
- Tick/order-book recording for forward replay (cannot be reconstructed retroactively)
- Robust execution model including brokerage, taxes, slippage, gap handling and futures/option contract multipliers
