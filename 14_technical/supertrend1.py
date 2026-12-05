"""
Fetch Ethereum (ETHUSDT) 1-hour data from TradingView, compute Supertrend,
and plot candles + indicator with Plotly.

Libraries (installed in .venv): pandas, numpy, plotly, websocket-client
"""
import json
import random
import re
import string

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from websocket import create_connection

SYMBOL = "ETHUSDT"
EXCHANGE = "BINANCE"
TIMEZONE = "UTC"   # crypto trades 24/7; chart shown in UTC
INTERVAL = "60"      # TradingView resolution: "60" = 1 hour
ATR_PERIOD = 20
MULTIPLIER = 3.0
YEARS = 3


# ---------------- TradingView data fetcher ----------------
def _frame(func, params):
    msg = json.dumps({"m": func, "p": params}, separators=(",", ":"))
    return f"~m~{len(msg)}~m~{msg}"


def get_tv_history(symbol, exchange, interval, n_bars):
    """Download OHLCV bars from TradingView's chart websocket (anonymous)."""
    ws = create_connection("wss://data.tradingview.com/socket.io/websocket",
                           header={"Origin": "https://www.tradingview.com"}, timeout=20)
    session = "cs_" + "".join(random.choices(string.ascii_lowercase, k=12))
    symbol_spec = "=" + json.dumps({"symbol": f"{exchange}:{symbol}", "adjustment": "splits"})
    for func, params in [
        ("set_auth_token", ["unauthorized_user_token"]),
        ("chart_create_session", [session, ""]),
        ("resolve_symbol", [session, "symbol_1", symbol_spec]),
        ("create_series", [session, "s1", "s1", "symbol_1", interval, n_bars]),
    ]:
        ws.send(_frame(func, params))

    bars = {}
    count_at_last_request = 0
    try:
        while True:
            raw = ws.recv()
            for part in re.split(r"~m~\d+~m~", raw):
                if not part:
                    continue
                if part.startswith("~h~"):          # heartbeat: echo it back
                    ws.send(f"~m~{len(part)}~m~{part}")
                    continue
                try:
                    msg = json.loads(part)
                except json.JSONDecodeError:
                    continue
                m = msg.get("m") if isinstance(msg, dict) else None
                if m in ("timescale_update", "du"):
                    for bar in msg["p"][1].get("s1", {}).get("s", []):
                        t, o, h, l, c, *v = bar["v"]
                        bars[t] = (o, h, l, c, v[0] if v else 0.0)
                elif m in ("symbol_error", "series_error", "critical_error"):
                    raise RuntimeError(f"TradingView error: {msg['p']}")
                elif m == "series_completed":
                    # Page back for older bars until we have enough or no more arrive
                    if len(bars) >= n_bars or len(bars) == count_at_last_request:
                        raise StopIteration
                    count_at_last_request = len(bars)
                    ws.send(_frame("request_more_data",
                                   [session, "s1", min(5000, n_bars - len(bars))]))
    except StopIteration:
        pass
    finally:
        ws.close()

    if not bars:
        raise RuntimeError("No data returned from TradingView")
    df = pd.DataFrame.from_dict(bars, orient="index",
                               columns=["open", "high", "low", "close", "volume"])
    # Epoch seconds (UTC) -> chart timezone
    df.index = (pd.to_datetime(df.index, unit="s", utc=True)
                .tz_convert(TIMEZONE).tz_localize(None))
    df.index.name = "datetime"
    return df.sort_index()


def fetch_data():
    # 24 hourly bars/day * 365 days * 3 years ≈ 26,300 bars -> ask for a bit more, trim later
    df = get_tv_history(SYMBOL, EXCHANGE, INTERVAL, n_bars=27000)
    start = df.index.max() - pd.DateOffset(years=YEARS)
    df = df[df.index >= start]
    if df.index.min() > start + pd.Timedelta(days=7):
        print(f"Note: TradingView returned data only from {df.index.min()} "
              f"(bar limit without login).")
    return df


def supertrend(df, period=ATR_PERIOD, multiplier=MULTIPLIER):
    high, low, close = df["high"], df["low"], df["close"]

    # True Range and Wilder ATR (same as TradingView's ta.atr)
    prev_close = close.shift(1)
    tr = pd.concat([high - low,
                    (high - prev_close).abs(),
                    (low - prev_close).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / period, adjust=False).mean()

    hl2 = (high + low) / 2
    basic_upper = (hl2 + multiplier * atr).to_numpy()
    basic_lower = (hl2 - multiplier * atr).to_numpy()
    c = close.to_numpy()
    n = len(df)

    final_upper = np.zeros(n)
    final_lower = np.zeros(n)
    st = np.zeros(n)
    direction = np.ones(n, dtype=int)  # 1 = uptrend, -1 = downtrend

    final_upper[0], final_lower[0] = basic_upper[0], basic_lower[0]
    st[0] = final_lower[0]
    for i in range(1, n):
        # Bands only tighten while price stays on the right side
        final_upper[i] = (basic_upper[i]
                          if basic_upper[i] < final_upper[i - 1] or c[i - 1] > final_upper[i - 1]
                          else final_upper[i - 1])
        final_lower[i] = (basic_lower[i]
                          if basic_lower[i] > final_lower[i - 1] or c[i - 1] < final_lower[i - 1]
                          else final_lower[i - 1])

        if direction[i - 1] == 1:
            direction[i] = -1 if c[i] < final_lower[i] else 1
        else:
            direction[i] = 1 if c[i] > final_upper[i] else -1
        st[i] = final_lower[i] if direction[i] == 1 else final_upper[i]

    out = df.copy()
    out["atr"] = atr
    out["supertrend"] = st
    out["direction"] = direction
    out.iloc[:period, out.columns.get_indexer(["supertrend", "direction"])] = np.nan
    return out


def plot(df):
    up = df["supertrend"].where(df["direction"] == 1)
    down = df["supertrend"].where(df["direction"] == -1)
    flips = df["direction"].diff().fillna(0)
    buys = df[flips > 0]
    sells = df[flips < 0]

    fig = go.Figure()
    fig.add_trace(go.Candlestick(x=df.index, open=df["open"], high=df["high"],
                                 low=df["low"], close=df["close"], name=SYMBOL))
    fig.add_trace(go.Scatter(x=df.index, y=up, mode="lines", name="Supertrend (up)",
                             line=dict(color="green", width=1.5)))
    fig.add_trace(go.Scatter(x=df.index, y=down, mode="lines", name="Supertrend (down)",
                             line=dict(color="red", width=1.5)))
    fig.add_trace(go.Scatter(x=buys.index, y=buys["low"] * 0.997, mode="markers", name="Buy",
                             marker=dict(symbol="triangle-up", color="green", size=10)))
    fig.add_trace(go.Scatter(x=sells.index, y=sells["high"] * 1.003, mode="markers", name="Sell",
                             marker=dict(symbol="triangle-down", color="red", size=10)))

    fig.update_layout(
        title=f"{EXCHANGE}:{SYMBOL} 1H — Supertrend ({ATR_PERIOD}, {MULTIPLIER}) — times in {TIMEZONE}",
        xaxis_title=f"Time ({TIMEZONE})",
        xaxis_rangeslider_visible=False,
        template="plotly_white",
        height=750,
        hovermode="x unified",
    )
    fig.show()


if __name__ == "__main__":
    data = fetch_data()
    print(f"Fetched {len(data)} bars: {data.index.min()} -> {data.index.max()}")
    result = supertrend(data)
    print(result.tail(10))
    plot(result)
