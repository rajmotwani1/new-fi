import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from datetime import date, timedelta
from src.upstox_client import UpstoxClient
from src.analytics import add_indicators, make_chart, summarize_market
from src.backtest import ema_backtest, performance_stats
from src.data_utils import normalize_candles, load_csv
from src.participant_options import parse_participant_report, build_position_table, classify_bias

DEFAULT_KEYS = {
    "NIFTY 50": "NSE_INDEX|Nifty 50",
    "BANKNIFTY": "NSE_INDEX|Nifty Bank",
}

def _client():
    token = st.session_state.get("access_token", "").strip()
    return UpstoxClient(token) if token else None

def _auth_box():
    with st.expander("🔐 Connect Upstox (token stays in this browser session)", expanded=not bool(st.session_state.get("access_token"))):
        token = st.text_input("Upstox access token", type="password", key="token_input")
        if st.button("Connect token"):
            if token.strip():
                st.session_state["access_token"] = token.strip()
                st.success("Token stored in this Streamlit session. It is not written to the project files.")
                st.rerun()
            else:
                st.warning("Paste a valid access token.")
        st.caption("For local use, do not commit tokens to GitHub. Token expiry/renewal is controlled by Upstox.")

def _instrument_picker(prefix=""):
    market = st.selectbox("Market", list(DEFAULT_KEYS), key=f"{prefix}market")
    default = DEFAULT_KEYS[market]
    instrument = st.text_input("Upstox instrument key", value=default, key=f"{prefix}instrument")
    return market, instrument.strip()

def live_page():
    st.header("📡 Live Market")
    st.info("This first release uses authenticated Upstox REST quote snapshots with a manual refresh. It is not a continuous tick-by-tick WebSocket terminal yet.")
    _auth_box()
    market, instrument = _instrument_picker("live")
    c1, c2 = st.columns([1, 1])
    with c1:
        if st.button("Fetch latest quote", type="primary", use_container_width=True):
            client = _client()
            if not client:
                st.error("Connect your Upstox access token first.")
            else:
                try:
                    payload = client.full_quote(instrument)
                    st.session_state["last_quote"] = payload
                    st.session_state["last_quote_instrument"] = instrument
                except Exception as e:
                    st.error(f"Quote request failed: {e}")
    with c2:
        st.caption("Use a current valid instrument key from Upstox instrument master. Index spot has no traded order book; use futures/options contracts for executable depth.")
    payload = st.session_state.get("last_quote")
    if payload and st.session_state.get("last_quote_instrument") == instrument:
        data = payload.get("data", {})
        item = next(iter(data.values()), {}) if isinstance(data, dict) else {}
        ltp = item.get("last_price", item.get("ltp"))
        prev = item.get("cp", item.get("prev_close_price"))
        volume = item.get("volume")
        oi = item.get("oi")
        cols = st.columns(4)
        cols[0].metric("Last price", f"{ltp:,.2f}" if isinstance(ltp, (int,float)) else "—")
        cols[1].metric("Volume", f"{volume:,}" if isinstance(volume, (int,float)) else "—")
        cols[2].metric("Open interest", f"{oi:,}" if isinstance(oi, (int,float)) else "—")
        cols[3].metric("Previous close", f"{prev:,.2f}" if isinstance(prev, (int,float)) else "—")
        st.subheader("Market depth snapshot")
        depth = item.get("market_depth") or item.get("depth") or {}
        bids = depth.get("buy", depth.get("bids", [])) if isinstance(depth, dict) else []
        asks = depth.get("sell", depth.get("asks", [])) if isinstance(depth, dict) else []
        rows=[]
        for side, arr in [("Bid", bids), ("Ask", asks)]:
            for level, q in enumerate(arr[:30], 1):
                rows.append({"Side":side, "Level":level, "Price":q.get("price", q.get("bp")), "Quantity":q.get("quantity", q.get("bidQ", q.get("askQ")))})
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        else:
            st.warning("Depth fields were not present in this response. Check instrument type and your feed entitlement.")
        with st.expander("Raw response (debug)"):
            st.json(payload)
    else:
        st.warning("No quote loaded yet. Connect Upstox and fetch a quote.")

    st.subheader("Historical candles quick view")
    st.caption("Use Backtest & Replay for date-range selection, charting and strategy tests.")
    st.write("Live module is intentionally kept separate from historical analysis.")

def _get_history(instrument, interval, start, end):
    client = _client()
    if not client:
        raise RuntimeError("Connect Upstox token in the sidebar section first.")
    unit = "hours" if interval == "60" else "minutes"
    iv = "1" if interval == "60" else interval
    return client.historical_candles(instrument, unit, iv, start, end)

def backtest_page():
    st.header("🧪 Backtest & Historical Replay")
    st.caption("Historical research is separate from live quotes. Backtests use candle data and clearly state when tick/order-book history is unavailable.")
    _auth_box()
    source = st.radio("Historical data source", ["Upstox Historical API", "Upload OHLCV CSV"], horizontal=True)
    df = None
    if source == "Upstox Historical API":
        market, instrument = _instrument_picker("bt")
        col1,col2,col3 = st.columns(3)
        with col1:
            interval_label = st.selectbox("Timeframe", ["1 min","3 min","5 min","15 min","30 min","1 hour"], index=2)
        interval = {"1 min":"1","3 min":"3","5 min":"5","15 min":"15","30 min":"30","1 hour":"60"}[interval_label]
        with col2:
            start = st.date_input("From", value=date.today()-timedelta(days=25))
        with col3:
            end = st.date_input("To", value=date.today()-timedelta(days=1))
        st.caption("Upstox V3 minute/hour history starts Jan 2022. For 1–15 minute candles, fetch in ranges no longer than one month per request; for intervals above 15 minutes, no longer than one quarter.")
        if st.button("Load historical candles", type="primary"):
            try:
                candles = _get_history(instrument, interval, start.isoformat(), end.isoformat())
                st.session_state["bt_df"] = normalize_candles(candles)
                st.session_state["bt_source"] = f"Upstox API · {instrument} · {interval_label}"
            except Exception as e:
                st.error(f"Historical request failed: {e}")
    else:
        uploaded = st.file_uploader("Upload CSV", type=["csv"])
        if uploaded:
            try:
                st.session_state["bt_df"] = load_csv(uploaded)
                st.session_state["bt_source"] = f"Uploaded CSV · {uploaded.name}"
            except Exception as e:
                st.error(f"Could not read CSV: {e}")
        st.caption("CSV columns required: timestamp, open, high, low, close, volume. Optional: oi. Timestamp can be a date/time string.")

    df = st.session_state.get("bt_df")
    if df is None or df.empty:
        st.info("Load historical candles or upload a CSV to begin.")
        return
    st.success(f"Loaded {len(df):,} candles · {st.session_state.get('bt_source','Historical data')}")
    df = add_indicators(df)
    stats = summarize_market(df)
    c = st.columns(4)
    c[0].metric("Candles", f"{len(df):,}")
    c[1].metric("Latest close", f"{df.close.iloc[-1]:,.2f}")
    c[2].metric("Period high", f"{stats['high']:,.2f}")
    c[3].metric("Period low", f"{stats['low']:,.2f}")
    st.plotly_chart(make_chart(df), use_container_width=True)
    with st.expander("Indicator settings"):
        ema_fast = st.number_input("Fast EMA", 2, 100, 9)
        ema_slow = st.number_input("Slow EMA", 3, 300, 21)
        show_vwap = st.checkbox("Calculate VWAP", True)
        if show_vwap:
            st.caption("VWAP is calculated from available candle typical price × volume; this is an approximation when only OHLCV bars are available.")
    df = add_indicators(df, ema_fast=int(ema_fast), ema_slow=int(ema_slow))
    st.subheader("Strategy backtest – EMA crossover")
    st.caption("Long-only example strategy for research, not a recommendation. Signals execute on the next candle to reduce look-ahead bias.")
    a,b,c = st.columns(3)
    with a: initial = st.number_input("Initial capital (₹)", min_value=1000, value=100000, step=10000)
    with b: qty = st.number_input("Quantity", min_value=1, value=1, step=1)
    with c: cost_bps = st.number_input("Estimated round-trip cost (bps)", min_value=0.0, max_value=100.0, value=10.0, step=1.0)
    result = ema_backtest(df, int(ema_fast), int(ema_slow), float(initial), int(qty), float(cost_bps))
    m = performance_stats(result, float(initial))
    k = st.columns(5)
    k[0].metric("Net P&L", f"₹{m['net_pnl']:,.0f}")
    k[1].metric("Return", f"{m['return_pct']:.2f}%")
    k[2].metric("Win rate", f"{m['win_rate']:.1f}%")
    k[3].metric("Max drawdown", f"{m['max_drawdown']:.2f}%")
    k[4].metric("Closed trades", f"{m['trades']}")
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=result.index, y=result["equity"], name="Equity curve"))
    fig.update_layout(height=300, margin=dict(l=10,r=10,t=30,b=10), title="Backtest equity curve")
    st.plotly_chart(fig, use_container_width=True)
    trades = result[result["trade_event"] != ""]
    st.subheader("Trade log")
    if trades.empty:
        st.info("No completed trades for these settings.")
    else:
        st.dataframe(trades[["close","trade_event","position","equity"]].tail(300), use_container_width=True)
    st.download_button("Download backtest results CSV", result.to_csv(index=True).encode("utf-8"), "backtest_results.csv", "text/csv")
    st.warning("This is a candle-based backtest. It does not reconstruct historical bid/ask depth, true footprint, participant identity or actual liquidations. Results depend on data quality and costs entered.")


def fii_options_page():
    st.header("🧭 FII / DII / PRO / CLIENT Options Intelligence")
    st.caption("Participant-category aggregate positioning from NSE Participant-wise Open Interest reports. This does NOT identify the participant behind an individual strike/order.")
    st.markdown("[Download official NSE derivatives reports](https://www.nseindia.com/all-reports-derivatives)")
    st.info("Upload one or more official Participant-wise Open Interest CSV reports. The report normally contains Index Options Call/Put Long and Short columns by participant category. Futures positioning is not used to infer option direction.")

    uploads = st.file_uploader(
        "Upload NSE Participant-wise Open Interest CSV file(s)",
        type=["csv"],
        accept_multiple_files=True,
        key="participant_oi_upload"
    )
    if not uploads:
        st.markdown("""
        **What this module will show**
        - FII / DII / PRO / CLIENT: Long Call, Short Call, Long Put, Short Put
        - Net Call and Net Put exposure (contracts)
        - Previous-session change when multiple dated reports are uploaded
        - A cautious positioning bias, with the underlying figures visible
        """)
        return

    frames = []
    errors = []
    for f in uploads:
        try:
            raw = pd.read_csv(f)
            parsed = parse_participant_report(raw)
            parsed["source_file"] = f.name
            frames.append(parsed)
        except Exception as e:
            errors.append(f"{f.name}: {e}")

    for err in errors:
        st.error(err)
    if not frames:
        st.warning("No usable participant report was parsed. Please upload the official NSE Participant-wise Open Interest CSV (not the FII derivatives summary).")
        return

    all_data = pd.concat(frames, ignore_index=True)
    st.success(f"Parsed {len(frames)} report(s). Check the source file and report date before interpreting changes.")
    selected_file = st.selectbox("Report to inspect", sorted(all_data["source_file"].unique()))
    current = all_data[all_data["source_file"] == selected_file].copy()
    table = build_position_table(current)

    st.subheader("Participant-wise index options positioning")
    st.dataframe(table, use_container_width=True, hide_index=True)

    st.subheader("Net option exposure")
    chart_df = table.set_index("Participant")[["Net Call (Long − Short)", "Net Put (Long − Short)"]]
    st.bar_chart(chart_df)

    st.subheader("Positioning interpretation")
    for _, row in table.iterrows():
        bias, note = classify_bias(row)
        st.write(f"**{row['Participant']} — {bias}** · {note}")

    if all_data["source_file"].nunique() >= 2:
        st.subheader("Change versus previous uploaded report")
        files = sorted(all_data["source_file"].unique())
        current_file = st.selectbox("Current report", files, index=len(files)-1, key="current_participant_file")
        previous_options = [x for x in files if x != current_file]
        previous_file = st.selectbox("Previous report", previous_options, index=max(0, len(previous_options)-1), key="previous_participant_file")
        cur = build_position_table(all_data[all_data["source_file"] == current_file]).set_index("Participant")
        prev = build_position_table(all_data[all_data["source_file"] == previous_file]).set_index("Participant")
        numeric = [
            "Long Call", "Short Call", "Long Put", "Short Put",
            "Net Call (Long − Short)", "Net Put (Long − Short)"
        ]
        delta = cur[numeric].subtract(prev[numeric], fill_value=0)
        delta.insert(0, "Participant", delta.index)
        st.dataframe(delta.reset_index(drop=True), use_container_width=True, hide_index=True)
        st.caption("Change is current uploaded report minus previous uploaded report. Upload reports in chronological order and verify their dates.")

    st.download_button(
        "Download parsed positioning CSV",
        table.to_csv(index=False).encode("utf-8"),
        "participant_options_positioning.csv",
        "text/csv"
    )
    st.warning("Long Call / Short Call / Long Put / Short Put are aggregate participant-category open interest, not necessarily today's fresh trades. OI changes between reports help estimate additions/reductions. A long call can be a hedge or part of a spread; do not treat this table alone as a trading signal.")

def institutional_page():
    st.header("🏦 FII / DII History")
    st.caption("Upload official NSE participant-wise / FII derivatives / cash-market reports. This section does not fabricate live participant positioning.")
    st.markdown("[Open NSE Derivatives Reports](https://www.nseindia.com/all-reports-derivatives) · [NSE Reports](https://www.nseindia.com/all-reports)")
    uploaded = st.file_uploader("Upload NSE CSV/XLSX report", type=["csv","xlsx"], key="institutional_upload")
    if uploaded:
        try:
            if uploaded.name.lower().endswith(".xlsx"):
                df = pd.read_excel(uploaded)
            else:
                df = pd.read_csv(uploaded)
            st.success(f"Loaded {len(df)} rows from {uploaded.name}")
            st.dataframe(df, use_container_width=True, height=420)
            st.download_button("Download normalized source copy", df.to_csv(index=False).encode(), "institutional_source.csv", "text/csv")
        except Exception as e:
            st.error(f"Could not parse report: {e}")
    else:
        st.info("Upload official reports to inspect and compare historical institutional positioning. NSE report layouts can change, so raw-source preservation is enabled in this first version.")
