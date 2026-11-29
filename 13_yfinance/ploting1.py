import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# Read hourly Reliance data
data = pd.read_csv("/Users/algo_trading_2026/batch39/13_yfinance/reliance_1h.csv", index_col="Datetime", parse_dates=True)

# Simple Moving Average = average of the last N closing prices
data["SMA_20"] = data["Close"].rolling(window=20).mean()
data["SMA_50"] = data["Close"].rolling(window=50).mean()
print(data[["Close", "SMA_20", "SMA_50"]])

# Use text labels as x so the axis is a list of candles, not a time scale.
# This way nights/weekends/holidays don't leave gaps in the chart.
x = data.index.strftime("%d %b %H:%M")

# Two rows: candles + SMAs on top (70%), volume below (30%), sharing the x-axis
fig = make_subplots(rows=2, cols=1, shared_xaxes=True,
                    row_heights=[0.7, 0.3], vertical_spacing=0.03)

# Candlestick chart
fig.add_trace(go.Candlestick(
    x=x,
    open=data["Open"], high=data["High"], low=data["Low"], close=data["Close"],
    name="RELIANCE.NS",
), row=1, col=1)

# SMA lines on top of the candles
fig.add_trace(go.Scatter(x=x, y=data["SMA_20"], mode="lines", name="SMA 20",
                         line=dict(color="blue", width=1.5)), row=1, col=1)
fig.add_trace(go.Scatter(x=x, y=data["SMA_50"], mode="lines", name="SMA 50",
                         line=dict(color="orange", width=1.5)), row=1, col=1)

# Volume bars: green if candle closed up, red if down
colors = ["green" if c >= o else "red" for o, c in zip(data["Open"], data["Close"])]
fig.add_trace(go.Bar(x=x, y=data["Volume"], marker_color=colors, name="Volume", showlegend=False),
              row=2, col=1)

# Category axis, with a tick label at the first candle of each day (every 7 hourly candles)
fig.update_xaxes(type="category", tickvals=x[::7], tickangle=-45)

fig.update_layout(
    title="Reliance Industries (RELIANCE.NS) - 1 hour candles with SMA 20 & 50",
    yaxis_title="Price (₹)",
    yaxis2_title="Volume",
    xaxis_rangeslider_visible=False,  # hide the default range slider under the candles
    legend=dict(orientation="h", y=1.05, x=0),
    height=700,
    template="plotly_white",
)

fig.write_html("/Users/algo_trading_2026/batch39/13_yfinance/reliance_1h.html")
fig.show()  # opens an interactive chart in your browser
