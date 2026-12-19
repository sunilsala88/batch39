"""
Fetch Ethereum (BINANCE:ETHUSDT) 1-hour data from TradingView, compute the
Donchian Channel and ATR, and plot them with Plotly (times in UTC).

Reuses the TradingView fetcher from supertrend1.py (same data and instrument).
Libraries (installed in .venv): pandas, numpy, plotly, websocket-client
"""
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from supertrend1 import EXCHANGE, SYMBOL, TIMEZONE, fetch_data

DC_LENGTH = 20
ATR_LENGTH = 14


def donchian_channel(df, length=DC_LENGTH):
    out = df.copy()
    out["dc_upper"] = df["high"].rolling(length).max()
    out["dc_lower"] = df["low"].rolling(length).min()
    out["dc_middle"] = (out["dc_upper"] + out["dc_lower"]) / 2
    return out


def atr(df, length=ATR_LENGTH):
    prev_close = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"],
                    (df["high"] - prev_close).abs(),
                    (df["low"] - prev_close).abs()], axis=1).max(axis=1)
    # Wilder's smoothing (RMA), same as TradingView's ta.atr
    out = df.copy()
    out["tr"] = tr
    out["atr"] = tr.ewm(alpha=1 / length, adjust=False, min_periods=length).mean()
    return out


def plot(df):
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.03,
                        row_heights=[0.72, 0.28],
                        subplot_titles=(f"Donchian Channel ({DC_LENGTH})", f"ATR ({ATR_LENGTH})"))

    fig.add_trace(go.Candlestick(x=df.index, open=df["open"], high=df["high"],
                                 low=df["low"], close=df["close"], name=SYMBOL), row=1, col=1)
    # Lower first, then upper filled down to it
    fig.add_trace(go.Scatter(x=df.index, y=df["dc_lower"], mode="lines", name="DC lower",
                             line=dict(color="royalblue", width=1)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df["dc_upper"], mode="lines", name="DC upper",
                             line=dict(color="royalblue", width=1),
                             fill="tonexty", fillcolor="rgba(65,105,225,0.08)"), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df["dc_middle"], mode="lines", name="DC middle",
                             line=dict(color="orange", width=1, dash="dot")), row=1, col=1)

    fig.add_trace(go.Scatter(x=df.index, y=df["atr"], mode="lines", name=f"ATR {ATR_LENGTH}",
                             line=dict(color="crimson", width=1.2)), row=2, col=1)

    fig.update_layout(
        title=f"{EXCHANGE}:{SYMBOL} 1H — Donchian Channel & ATR — times in {TIMEZONE}",
        xaxis_rangeslider_visible=False,
        template="plotly_white",
        height=850,
        hovermode="x unified",
    )
    fig.update_xaxes(title_text=f"Time ({TIMEZONE})", row=2, col=1)
    fig.update_yaxes(title_text="Price", row=1, col=1)
    fig.update_yaxes(title_text="ATR", row=2, col=1)
    fig.show()


if __name__ == "__main__":
    data = fetch_data()
    print(f"Fetched {len(data)} bars: {data.index.min()} -> {data.index.max()} ({TIMEZONE})")
    result = atr(donchian_channel(data))
    print(result[["close", "dc_lower", "dc_middle", "dc_upper", "atr"]].tail(10))
    plot(result)
