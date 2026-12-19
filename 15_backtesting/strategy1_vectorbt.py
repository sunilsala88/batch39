"""30/50 SMA crossover on NIFTY 50 using vectorbt.

Same rules as strategy1.py (backtesting.py) and strategy1_backtrader.py:
  - 30 SMA crosses above 50 SMA -> go long with all cash (whole units)
  - 30 SMA crosses below 50 SMA -> close the long
  - signal on today's close, fill at next day's open
  - cash 10,00,000, commission 0.05% per trade
"""
from pathlib import Path

import pandas as pd
import vectorbt as vbt

from strategy1 import load_nifty

HERE = Path(__file__).parent

df = load_nifty()
close, open_ = df["Close"], df["Open"]

# indicators (simple moving averages)
fast = vbt.MA.run(close, 30, short_name="sma30")
slow = vbt.MA.run(close, 50, short_name="sma50")

# signals on today's close ...
entries = fast.ma_crossed_above(slow)
exits = fast.ma_crossed_below(slow)

# ... executed at the NEXT day's open (avoid look-ahead)
entries = entries.shift(1, fill_value=False)
exits = exits.shift(1, fill_value=False)

pf = vbt.Portfolio.from_signals(
    close,
    entries,
    exits,
    price=open_,          # fill price = open of the bar where the shifted signal lands
    init_cash=1_000_000,
    fees=0.0005,          # 0.05% per trade
    size=float("inf"),    # use all available cash
    size_granularity=1,   # whole units only
    freq="1D",
)

# annualise using ~252 trading days instead of vectorbt's default 365
stats = pf.stats(settings=dict(year_freq="252D"))
buy_hold_from_warmup = (close.iloc[-1] / close.iloc[49] - 1) * 100

print(stats.to_string())
print(f"\nBuy & Hold from SMA50 warm-up [%]   {buy_hold_from_warmup:.2f}")

trades = pf.trades.records_readable
print("\nTrades:")
print(trades[["Entry Timestamp", "Exit Timestamp", "Size", "Avg Entry Price",
              "Avg Exit Price", "PnL", "Return", "Status"]].to_string())

wins = trades.loc[trades.Return > 0, "Return"] * 100
losses = trades.loc[trades.Return <= 0, "Return"] * 100
print(f"\nAvg win {wins.mean():.2f}%  |  Avg loss {losses.mean():.2f}%  |  "
      f"R:R 1:{wins.mean() / abs(losses.mean()):.2f}")

fig = pf.plot(subplots=["orders", "trade_pnl", "cum_returns"])
fig.add_scatter(x=close.index, y=fast.ma, name="SMA 30", row=1, col=1)
fig.add_scatter(x=close.index, y=slow.ma, name="SMA 50", row=1, col=1)
fig.write_html(HERE / "sma_cross_30_50_vectorbt.html")
print(f"\nChart saved to {HERE / 'sma_cross_30_50_vectorbt.html'}")
