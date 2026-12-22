"""Supertrend + EMA strategy (settings optimised on daily gold) run on ADANIENT 1-minute data.

Multi-timeframe: Supertrend is computed on 1-HOUR candles (09:15-10:15, 10:15-11:15, ...),
EMA and trading stay on 1-minute bars. An hourly Supertrend value is only used after
that hour has closed (no look-ahead).

Settings carried over from super_ema_research.py:
    EMA 10, Supertrend period 20, multiplier 4.0, EMA-slope filter (EMA up > 1% over 10 bars)

Entry : Supertrend bullish AND candle LOW above EMA AND (slope filter)
Exit  : Supertrend bearish AND candle HIGH below EMA
Variants:
    exact            - settings exactly as optimised on daily data
    no_filter        - slope filter off (1% in 10 minutes is very rare)
    slope_scaled     - slope filter scaled for 1-min bars (EMA up > 0.1% over 10 bars)
    intraday         - no filter, flat by 15:15, no new entries after 15:00 (MIS style)
"""
import warnings
from datetime import time
from pathlib import Path

import pandas as pd
from backtesting import Backtest

import super_ema as se
from super_ema_research import SuperEmaF, ema_slope

warnings.filterwarnings("ignore")
pd.set_option("display.width", 200)

HERE = Path(__file__).parent
DATA = HERE.parent / "nifty50_1min" / "ADANIENT-EQ.parquet"
CASH, COMM = 100_000, 0.0005          # 0.05% per side
PARAMS = dict(ema_period=10, st_period=20, st_mult=4.0)


def load():
    df = pd.read_parquet(DATA)
    df.index = df.index.tz_localize(None)        # backtesting.py prefers naive timestamps
    return df.rename(columns=str.capitalize)[["Open", "High", "Low", "Close", "Volume"]]


def htf_supertrend(df, rule, period, mult):
    """Supertrend direction on `rule` candles, forward-filled onto the 1-min index."""
    h = df.resample(rule, offset="15min", label="right", closed="left").agg(
        {"High": "max", "Low": "min", "Close": "last"}).dropna()
    d = pd.Series(se.supertrend(h.High.values, h.Low.values, h.Close.values, period, mult),
                  index=h.index)
    # value labelled at the candle's close time -> visible from that minute onward
    return d.reindex(df.index.union(d.index)).ffill().reindex(df.index).values


class SuperEma1m(SuperEmaF):
    st_tf = "60min"          # Supertrend timeframe
    slope_min = 1.0          # % EMA rise over 10 bars required by the slope filter
    intraday = False
    last_entry = time(15, 0)
    square_off = time(15, 15)

    def init(self):
        d = self.data
        self.ema = self.I(se.ema, d.Close, self.ema_period, name=f"EMA{self.ema_period}")
        self.st_dir = self.I(htf_supertrend, d.df, self.st_tf, self.st_period, self.st_mult,
                             name=f"ST dir ({self.st_tf})", overlay=False)
        self.slope = self.I(ema_slope, d.Close, self.ema_period, name="EMA slope %", overlay=False)

    def trending(self):
        if self.filt == "slope":
            return self.slope[-1] > self.slope_min
        return True

    def next(self):
        if self.intraday:
            t = self.data.index[-1].time()
            if t >= self.square_off:
                if self.position:
                    self.position.close()
                return
            if not self.position and t >= self.last_entry:
                return
        super().next()


VARIANTS = {
    "exact":        dict(filt="slope", slope_min=1.0),
    "no_filter":    dict(filt="none"),
    "slope_scaled": dict(filt="slope", slope_min=0.1),
    "intraday":     dict(filt="none", intraday=True),
}
KEYS = ["Return [%]", "Buy & Hold Return [%]", "Sharpe Ratio", "Max. Drawdown [%]",
        "# Trades", "Win Rate [%]", "Profit Factor", "Avg. Trade [%]",
        "Avg. Trade Duration", "Exposure Time [%]", "Commissions [$]"]

if __name__ == "__main__":
    data = load()
    print(f"ADANIENT 1-min: {data.index[0]} -> {data.index[-1]}  ({len(data):,} bars)\n")

    bt = Backtest(data, SuperEma1m, cash=CASH, commission=COMM,
                  exclusive_orders=True, finalize_trades=True)
    results = {}
    for name, v in VARIANTS.items():
        results[name] = bt.run(**PARAMS, **v)
        if name == "exact":
            bt.plot(filename=str(HERE / "super_ema_adani_1min.html"),
                    open_browser=False, resample="5min")

    table = pd.DataFrame({k: s[KEYS] for k, s in results.items()}).T
    print(table.to_string())

    # same variants with zero commission, to see the raw edge
    bt0 = Backtest(data, SuperEma1m, cash=CASH, commission=0.0,
                   exclusive_orders=True, finalize_trades=True)
    print("\nReturn [%] with ZERO commission:")
    for name, v in VARIANTS.items():
        print(f"  {name:13s} {bt0.run(**PARAMS, **v)['Return [%]']:8.2f}")
