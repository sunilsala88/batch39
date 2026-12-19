"""XAUUSD (gold) daily — Supertrend + EMA long-only strategy with backtesting.py

Entry : candle LOW above EMA  AND  Supertrend is bullish
Exit  : Supertrend bearish AND candle HIGH below EMA (whole candle under EMA)

Data  : Yahoo has no spot XAUUSD, so we use gold futures GC=F (tracks spot closely).
"""
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf
from backtesting import Backtest, Strategy

HERE = Path(__file__).parent
CSV = HERE / "xauusd_15y.csv"


# ---------------------------------------------------------------- data
def load_gold(years=15):
    if CSV.exists():
        return pd.read_csv(CSV, index_col=0, parse_dates=True)
    df = yf.download("GC=F", period=f"{years}y", interval="1d",
                     auto_adjust=False, progress=False)
    df.columns = df.columns.get_level_values(0)          # drop ticker level
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    df.to_csv(CSV)
    return df


# ---------------------------------------------------------------- indicators
def ema(close, period):
    return pd.Series(close).ewm(span=period, adjust=False).mean().values


def supertrend(high, low, close, period=10, mult=3.0):
    """Returns direction array: +1 bullish, -1 bearish (standard Supertrend)."""
    high, low, close = map(lambda a: pd.Series(a), (high, low, close))
    prev_close = close.shift(1)
    tr = pd.concat([high - low, (high - prev_close).abs(),
                    (low - prev_close).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / period, adjust=False).mean().values   # Wilder ATR

    hl2 = ((high + low) / 2).values
    basic_up, basic_dn = hl2 - mult * atr, hl2 + mult * atr
    c = close.values
    n = len(c)
    final_up, final_dn = basic_up.copy(), basic_dn.copy()
    direction = np.ones(n)

    for i in range(1, n):
        final_up[i] = max(basic_up[i], final_up[i - 1]) if c[i - 1] > final_up[i - 1] else basic_up[i]
        final_dn[i] = min(basic_dn[i], final_dn[i - 1]) if c[i - 1] < final_dn[i - 1] else basic_dn[i]
        if direction[i - 1] == -1 and c[i] > final_dn[i - 1]:
            direction[i] = 1
        elif direction[i - 1] == 1 and c[i] < final_up[i - 1]:
            direction[i] = -1
        else:
            direction[i] = direction[i - 1]
    direction[:period] = np.nan                                   # warm-up
    return direction


# ---------------------------------------------------------------- strategy
class SuperEma(Strategy):
    ema_period = 50
    st_period = 10
    st_mult = 3.0

    def init(self):
        self.ema = self.I(ema, self.data.Close, self.ema_period, name=f"EMA{self.ema_period}")
        self.st_dir = self.I(supertrend, self.data.High, self.data.Low, self.data.Close,
                             self.st_period, self.st_mult, name="ST dir", overlay=False)

    def next(self):
        bullish = self.st_dir[-1] == 1
        if not self.position:
            if bullish and self.data.Low[-1] > self.ema[-1]:
                self.buy()
        elif self.st_dir[-1] == -1 and self.data.High[-1] < self.ema[-1]:
            self.position.close()


if __name__ == "__main__":
    data = load_gold()
    print(f"Data: {data.index[0].date()} -> {data.index[-1].date()}  ({len(data)} bars)\n")

    bt = Backtest(data, SuperEma, cash=100_000, commission=0.0005,
                  exclusive_orders=True, finalize_trades=True)
    stats = bt.run()
    print(stats)
    print("\nTrades:\n", stats["_trades"][["EntryTime", "ExitTime", "EntryPrice",
                                          "ExitPrice", "PnL", "ReturnPct"]].to_string())
    bt.plot(filename=str(HERE / "super_ema.html"), open_browser=False)
