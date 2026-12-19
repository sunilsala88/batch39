"""
Squeeze Momentum Indicator [LazyBear] (SQZMOM_LB), a Python port of the Pine script,
on Ethereum (BINANCE:ETHUSDT) 1-hour data from TradingView, plotted with Plotly (UTC).

Reuses the TradingView fetcher from supertrend1.py (same data and instrument).
Libraries (installed in .venv): pandas, numpy, plotly, websocket-client
"""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from supertrend1 import EXCHANGE, SYMBOL, TIMEZONE, fetch_data

LENGTH = 20            # BB Length
MULT = 2.0             # BB MultFactor (unused by the original script, see below)
LENGTH_KC = 20         # KC Length
MULT_KC = 1.5          # KC MultFactor
USE_TRUE_RANGE = True  # Use TrueRange (KC)


def linreg(series, length):
    """Pine linreg(src, length, 0): least-squares line over the window, value at the last bar."""
    x = np.arange(length)
    xc = x - x.mean()
    sxx = (xc ** 2).sum()

    def _last_fit(y):
        slope = np.dot(xc, y) / sxx
        return y.mean() + slope * xc[-1]

    return series.rolling(length).apply(_last_fit, raw=True)


def squeeze_momentum(df):
    high, low, close = df["high"], df["low"], df["close"]

    # Bollinger Bands. The original script uses multKC (1.5) here, not mult (2.0);
    # kept as-is so values match LazyBear's indicator on TradingView.
    basis = close.rolling(LENGTH).mean()
    dev = MULT_KC * close.rolling(LENGTH).std(ddof=0)
    upper_bb, lower_bb = basis + dev, basis - dev

    # Keltner Channels
    ma = close.rolling(LENGTH_KC).mean()
    if USE_TRUE_RANGE:
        prev_close = close.shift(1)
        rng = pd.concat([high - low, (high - prev_close).abs(), (low - prev_close).abs()],
                        axis=1).max(axis=1)
    else:
        rng = high - low
    rangema = rng.rolling(LENGTH_KC).mean()
    upper_kc, lower_kc = ma + rangema * MULT_KC, ma - rangema * MULT_KC

    sqz_on = (lower_bb > lower_kc) & (upper_bb < upper_kc)
    sqz_off = (lower_bb < lower_kc) & (upper_bb > upper_kc)
    no_sqz = ~sqz_on & ~sqz_off

    # Momentum: close minus the average of (Donchian midline, SMA), smoothed by linreg
    donchian_mid = (high.rolling(LENGTH_KC).max() + low.rolling(LENGTH_KC).min()) / 2
    val = linreg(close - (donchian_mid + ma) / 2, LENGTH_KC)

    prev_val = val.shift(1).fillna(0)  # nz(val[1])
    bar_color = np.where(val > 0,
                         np.where(val > prev_val, "lime", "green"),
                         np.where(val < prev_val, "red", "maroon"))
    sqz_color = np.where(no_sqz, "blue", np.where(sqz_on, "black", "gray"))

    out = df.copy()
    out["sqz_val"] = val
    out["sqz_on"] = sqz_on
    out["sqz_off"] = sqz_off
    out["no_sqz"] = no_sqz
    out["bar_color"] = bar_color
    out["sqz_color"] = sqz_color
    return out


def plot(df):
    df = df.dropna(subset=["sqz_val"])
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.03,
                        row_heights=[0.6, 0.4],
                        subplot_titles=(f"{EXCHANGE}:{SYMBOL} 1H",
                                        "Squeeze Momentum [LazyBear]  "
                                        "(cross: black = squeeze on, gray = squeeze off, blue = no squeeze)"))

    fig.add_trace(go.Candlestick(x=df.index, open=df["open"], high=df["high"],
                                 low=df["low"], close=df["close"], name=SYMBOL), row=1, col=1)

    fig.add_trace(go.Bar(x=df.index, y=df["sqz_val"], name="Momentum",
                         marker_color=df["bar_color"], marker_line_width=0), row=2, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=np.zeros(len(df)), mode="markers", name="Squeeze",
                             marker=dict(symbol="x-thin", size=6, line=dict(width=1.5),
                                         color=df["sqz_color"]),
                             customdata=np.where(df["sqz_on"], "on",
                                                 np.where(df["sqz_off"], "off", "none")),
                             hovertemplate="squeeze: %{customdata}<extra></extra>"),
                  row=2, col=1)
    # marker line colour must follow the per-point colour for the "x-thin" symbol
    fig.data[-1].marker.line.color = df["sqz_color"]

    fig.update_layout(
        title=f"{EXCHANGE}:{SYMBOL} 1H — SQZMOM_LB ({LENGTH}, {MULT_KC}, {LENGTH_KC}, {MULT_KC}) "
              f"— times in {TIMEZONE}",
        xaxis_rangeslider_visible=False,
        template="plotly_white",
        height=850,
        hovermode="x unified",
        bargap=0,
    )
    fig.update_xaxes(title_text=f"Time ({TIMEZONE})", row=2, col=1)
    fig.update_yaxes(title_text="Price", row=1, col=1)
    fig.update_yaxes(title_text="Momentum", row=2, col=1)
    fig.show()


if __name__ == "__main__":
    data = fetch_data()
    print(f"Fetched {len(data)} bars: {data.index.min()} -> {data.index.max()} ({TIMEZONE})")
    result = squeeze_momentum(data)
    print(result[["close", "sqz_val", "bar_color", "sqz_on", "sqz_off", "sqz_color"]].tail(10))
    plot(result)
