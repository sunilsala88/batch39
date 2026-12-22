"""ASIANPAINT multi-timeframe Supertrend + EMA (long only), built from 1-minute data.

1-min data is resampled into:
    15-min candles -> EMA is computed here, and trades are taken on these bars
    1-hour candles -> Supertrend is computed here (09:15-10:15, 10:15-11:15, ... 15:15-15:30)

An hourly Supertrend value is only used once that hour has CLOSED (no look-ahead):
e.g. the 09:15-10:15 hourly value first applies to the 15-min bar that closes at 10:15.

LONG  = POSITIONAL: 1-hr Supertrend bullish AND 15-min LOW above 15-min EMA; held overnight,
        exited only on the short signal (so one long rides a whole up-trend).
SHORT = INTRADAY: 1-hr Supertrend bearish AND 15-min HIGH below 15-min EMA; entries must fill
        by 14:45, squared off at 15:15 (or earlier on the long signal).
A long that hits the short signal reverses into a short (if before the short cut-off).
Variants: hybrid (main), both_intraday, long_only_positional (for comparison)
"""
import warnings
from datetime import time
from pathlib import Path

import pandas as pd
from backtesting import Backtest, Strategy

import super_ema as se

warnings.filterwarnings("ignore")
pd.set_option("display.width", 200)

HERE = Path(__file__).parent
DATA = HERE.parent / "nifty50_1min" / "ASIANPAINT-EQ.parquet"
CASH, COMM = 100_000, 0.0005          # 0.05% per side
PARAMS = dict(ema_period=20, st_period=10, st_mult=3.0)
AGG = {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}


def load_1min():
    df = pd.read_parquet(DATA)
    df.index = df.index.tz_localize(None)        # backtesting.py prefers naive timestamps
    return df.rename(columns=str.capitalize)[["Open", "High", "Low", "Close", "Volume"]]


def resample(df1, rule):
    """OHLCV candles anchored at 09:15, labelled by candle OPEN time."""
    return df1.resample(rule, offset="15min").agg(AGG).dropna()


def build(df1, st_period, st_mult):
    """15-min bars with the 1-hr Supertrend direction (as of each 15-min bar's close) attached."""
    m15 = resample(df1, "15min")
    h1 = resample(df1, "60min")
    h1_dir = pd.DataFrame({
        "avail": h1.index + pd.Timedelta("60min"),   # hour is known once it closes
        "ST_1h": se.supertrend(h1.High.values, h1.Low.values, h1.Close.values, st_period, st_mult),
    })
    # session's last hour (15:15-15:30) closes at 15:30, not 16:15
    h1_dir["avail"] = h1_dir["avail"].where(h1_dir["avail"].dt.time <= time(15, 30),
                                            h1_dir["avail"].dt.normalize() + pd.Timedelta("15h30min"))
    bars = pd.DataFrame({"close_time": m15.index + pd.Timedelta("15min")})
    merged = pd.merge_asof(bars, h1_dir, left_on="close_time", right_on="avail")
    m15["ST_1h"] = merged["ST_1h"].values
    return m15, h1


class SuperEmaMTF(Strategy):
    ema_period = 20
    st_period = 10           # used in build(); kept here for reporting
    st_mult = 3.0
    allow_short = True
    long_positional = True   # False -> longs are squared off at 15:15 too
    last_entry = time(15, 0)
    square_off = time(15, 15)

    def init(self):
        d = self.data
        self.ema = self.I(se.ema, d.Close, self.ema_period, name=f"EMA{self.ema_period} (15m)")
        self.st_dir = self.I(lambda x: x, d.ST_1h, name="ST dir (1h)", overlay=False)

    def next(self):
        # orders fill at the NEXT bar's open, so decide on this bar's CLOSE time:
        # the 15:00-15:15 bar closes at 15:15 -> square-off fills at 15:15 open, same day
        t = (self.data.index[-1] + pd.Timedelta("15min")).time()
        eod = t >= self.square_off
        short_ok = self.allow_short and t < self.last_entry       # short fills by 14:45
        long_ok = self.long_positional or t < self.last_entry     # positional longs: any time
        long_sig = self.st_dir[-1] == 1 and self.data.Low[-1] > self.ema[-1]
        short_sig = self.st_dir[-1] == -1 and self.data.High[-1] < self.ema[-1]

        if self.position.is_short:
            if long_sig and long_ok:
                self.buy()                    # exclusive_orders: closes short, opens long
            elif long_sig or eod:
                self.position.close()
        elif self.position.is_long:
            if short_sig and short_ok:
                self.sell()                   # closes long, opens intraday short
            elif short_sig or (eod and not self.long_positional):
                self.position.close()
        elif long_sig and long_ok:
            self.buy()
        elif short_sig and short_ok:
            self.sell()


VARIANTS = {
    "hybrid":               dict(long_positional=True, allow_short=True),
    "both_intraday":        dict(long_positional=False, allow_short=True),
    "long_only_positional": dict(long_positional=True, allow_short=False),
}
KEYS = ["Return [%]", "Buy & Hold Return [%]", "Sharpe Ratio", "Max. Drawdown [%]",
        "# Trades", "Win Rate [%]", "Profit Factor", "Avg. Trade [%]",
        "Avg. Trade Duration", "Exposure Time [%]", "Commissions [$]"]

if __name__ == "__main__":
    df1 = load_1min()
    m15, h1 = build(df1, PARAMS["st_period"], PARAMS["st_mult"])
    print(f"ASIANPAINT 1-min: {df1.index[0]} -> {df1.index[-1]}  ({len(df1):,} bars)")
    print(f"  -> {len(m15):,} 15-min candles, {len(h1):,} 1-hour candles")
    print(f"Params: EMA {PARAMS['ema_period']} on 15m, Supertrend({PARAMS['st_period']}, "
          f"{PARAMS['st_mult']}) on 1h, commission {COMM:.2%}/side\n")

    results, results0 = {}, {}
    for comm, store in ((COMM, results), (0.0, results0)):
        bt = Backtest(m15, SuperEmaMTF, cash=CASH, commission=comm,
                      exclusive_orders=True, finalize_trades=True)
        for name, v in VARIANTS.items():
            store[name] = bt.run(ema_period=PARAMS["ema_period"], **v)
            if comm and name == "hybrid":
                bt.plot(filename=str(HERE / "super_ema_asianpaint_mtf.html"), open_browser=False)

    table = pd.DataFrame({k: s[KEYS] for k, s in results.items()}).T
    print(table.to_string())
    print("\nReturn [%] with ZERO commission:")
    for name, s in results0.items():
        print(f"  {name:21s} {s['Return [%]']:8.2f}")

    tr = results["hybrid"]["_trades"]
    tr["Side"] = tr["Size"].gt(0).map({True: "long", False: "short"})
    print("\nLong vs short breakdown (hybrid, after commission):")
    print(tr.groupby("Side").agg(trades=("PnL", "size"), win_rate=("PnL", lambda x: (x > 0).mean() * 100),
                                 total_pnl=("PnL", "sum"), avg_ret_pct=("ReturnPct", lambda x: x.mean() * 100)
                                 ).round(2).to_string())
    tr["Overnight"] = tr.EntryTime.dt.date != tr.ExitTime.dt.date
    print("\nOvernight holds by side:", tr.groupby("Side").Overnight.sum().to_dict())
    print("\nLast 10 trades (hybrid):")
    print(tr[["Side", "EntryTime", "ExitTime", "EntryPrice", "ExitPrice",
              "ReturnPct"]].tail(10).to_string())
