"""
Fetch Ethereum (BINANCE:ETHUSDT) 1-hour data from TradingView, compute
Bollinger Bands, and plot candles + bands with Plotly (times in UTC).

Reuses the TradingView fetcher from supertrend1.py (same data and instrument).
Libraries (installed in .venv): pandas, numpy, plotly, websocket-client
"""
import pandas as pd
import plotly.graph_objects as go

from supertrend1 import EXCHANGE, SYMBOL, TIMEZONE, fetch_data

BB_LENGTH = 20
BB_MULT = 2.0


def bollinger_bands(df, length=BB_LENGTH, mult=BB_MULT):
    close = df["close"]
    basis = close.rolling(length).mean()
    # Population std (ddof=0), same as TradingView's ta.stdev
    dev = mult * close.rolling(length).std(ddof=0)

    out = df.copy()
    out["bb_basis"] = basis
    out["bb_upper"] = basis + dev
    out["bb_lower"] = basis - dev
    out["bb_width"] = (out["bb_upper"] - out["bb_lower"]) / basis
    out["bb_percent_b"] = (close - out["bb_lower"]) / (out["bb_upper"] - out["bb_lower"])
    return out


def plot(df):
    fig = go.Figure()
    fig.add_trace(go.Candlestick(x=df.index, open=df["open"], high=df["high"],
                                 low=df["low"], close=df["close"], name=SYMBOL))
    # Lower band first, then upper filled down to it
    fig.add_trace(go.Scatter(x=df.index, y=df["bb_lower"], mode="lines", name="Lower band",
                             line=dict(color="royalblue", width=1)))
    fig.add_trace(go.Scatter(x=df.index, y=df["bb_upper"], mode="lines", name="Upper band",
                             line=dict(color="royalblue", width=1),
                             fill="tonexty", fillcolor="rgba(65,105,225,0.08)"))
    fig.add_trace(go.Scatter(x=df.index, y=df["bb_basis"], mode="lines", name=f"Basis (SMA {BB_LENGTH})",
                             line=dict(color="orange", width=1.2)))

    fig.update_layout(
        title=f"{EXCHANGE}:{SYMBOL} 1H — Bollinger Bands ({BB_LENGTH}, {BB_MULT}) — times in {TIMEZONE}",
        xaxis_title=f"Time ({TIMEZONE})",
        xaxis_rangeslider_visible=False,
        template="plotly_white",
        height=750,
        hovermode="x unified",
    )
    fig.show()


if __name__ == "__main__":
    data = fetch_data()
    print(f"Fetched {len(data)} bars: {data.index.min()} -> {data.index.max()} ({TIMEZONE})")
    result = bollinger_bands(data)
    print(result[["close", "bb_lower", "bb_basis", "bb_upper", "bb_percent_b"]].tail(10))
    plot(result)
