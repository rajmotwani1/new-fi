import pandas as pd
import numpy as np

def ema_backtest(df, fast, slow, capital, qty, cost_bps):
    out = df.copy()
    f = out["close"].ewm(span=fast, adjust=False).mean()
    s = out["close"].ewm(span=slow, adjust=False).mean()
    signal = (f > s).astype(int)
    # Shift by one bar: a signal formed at close is acted on at next bar.
    position = signal.shift(1).fillna(0)
    out["position"] = position
    out["trade_event"] = ""
    changes = position.diff().fillna(position)
    out.loc[changes > 0, "trade_event"] = "BUY"
    out.loc[changes < 0, "trade_event"] = "EXIT"
    # Mark-to-market P&L from close-to-close changes while position is held.
    price_change = out["close"].diff().fillna(0)
    gross = price_change * position * qty
    turnover = (changes.abs() * out["close"] * qty)
    costs = turnover * (cost_bps / 10000.0)
    out["bar_pnl"] = gross - costs
    out["equity"] = capital + out["bar_pnl"].cumsum()
    out["trade_event"] = out["trade_event"].fillna("")
    return out

def performance_stats(result, capital):
    pnl = result["bar_pnl"]
    equity = result["equity"]
    closed = result["trade_event"].eq("EXIT").sum()
    # Approximate win rate by positive realized trade groups, using cumulative position segments.
    trade_returns=[]
    active=0.0
    for _, row in result.iterrows():
        active += float(row["bar_pnl"])
        if row["trade_event"] == "EXIT":
            trade_returns.append(active)
            active=0.0
    wins = sum(x > 0 for x in trade_returns)
    peak = equity.cummax()
    dd = (equity / peak - 1.0) * 100
    net = float(equity.iloc[-1] - capital)
    return {
        "net_pnl": net,
        "return_pct": net / capital * 100 if capital else 0,
        "win_rate": wins / len(trade_returns) * 100 if trade_returns else 0,
        "max_drawdown": float(dd.min()) if len(dd) else 0,
        "trades": int(closed),
    }
