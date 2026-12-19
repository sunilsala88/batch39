"""Which version of the Supertrend + EMA gold strategy should go live?

Everything is judged on the SAME out-of-sample period, using a rolling walk-forward:
    optimize on 5 years -> trade the next 1 year with those params -> slide 1 year -> repeat
The traded years are stitched together into one out-of-sample equity curve.

Variants compared
  * sideways filter : none | EMA slope > 1% over 10 bars | ADX > 25
  * param selection : fixed defaults (50/10/3)
                      walk-forward, best Sharpe
                      walk-forward, best SQN
                      walk-forward, best "plateau" Sharpe (avg of each combo + its neighbours,
                      so we pick a stable region rather than a lucky spike)
"""
import warnings
from itertools import product

import numpy as np
import pandas as pd
from backtesting import Backtest
from scipy.ndimage import uniform_filter

import super_ema as se

warnings.filterwarnings("ignore")
pd.set_option("display.width", 220)

CASH, COMM = 100_000, 0.0005
TRAIN_YEARS, TEST_YEARS = 5, 1
WARMUP = 250
GRID = dict(ema_period=[10, 20, 30, 50, 100, 200],
            st_period=[7, 10, 14, 20],
            st_mult=[2.0, 2.5, 3.0, 3.5, 4.0])
DEFAULT = dict(ema_period=50, st_period=10, st_mult=3.0)
FILTERS = ["none", "slope", "adx25"]


# ---------------------------------------------------------------- indicators
def adx(h, l, c, n=14):
    h, l, c = map(pd.Series, (h, l, c))
    up, dn = h.diff(), -l.diff()
    pdm = pd.Series(np.where((up > dn) & (up > 0), up, 0.0))
    mdm = pd.Series(np.where((dn > up) & (dn > 0), dn, 0.0))
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    w = lambda s: s.ewm(alpha=1 / n, adjust=False).mean()
    atr = w(tr)
    pdi, mdi = 100 * w(pdm) / atr, 100 * w(mdm) / atr
    return w(100 * (pdi - mdi).abs() / (pdi + mdi)).values


def ema_slope(c, period, k=10):
    e = pd.Series(se.ema(c, period))
    return ((e / e.shift(k) - 1) * 100).values


# ---------------------------------------------------------------- strategy
class SuperEmaF(se.SuperEma):
    filt = "none"
    trade_from = None

    def init(self):
        super().init()
        d = self.data
        self.adx = self.I(adx, d.High, d.Low, d.Close, name="ADX", overlay=False)
        self.slope = self.I(ema_slope, d.Close, self.ema_period, name="EMA slope %", overlay=False)

    def trending(self):
        if self.filt == "slope":
            return self.slope[-1] > 1.0
        if self.filt == "adx25":
            return self.adx[-1] > 25
        return True

    def next(self):
        if self.trade_from is not None and self.data.index[-1] < self.trade_from:
            return
        if not self.position:
            if self.st_dir[-1] == 1 and self.data.Low[-1] > self.ema[-1] and self.trending():
                self.buy()
        elif self.st_dir[-1] == -1 and self.data.High[-1] < self.ema[-1]:
            self.position.close()


def bt(df):
    return Backtest(df, SuperEmaF, cash=CASH, commission=COMM,
                    exclusive_orders=True, finalize_trades=True)


# ---------------------------------------------------------------- param selection
def grid_scores(train, filt):
    """Sharpe and SQN for every grid combo on the train window (3-D arrays)."""
    shape = tuple(len(v) for v in GRID.values())
    sharpe, sqn = np.full(shape, np.nan), np.full(shape, np.nan)
    b = bt(train)
    for idx in product(*(range(n) for n in shape)):
        p = {k: GRID[k][i] for k, i in zip(GRID, idx)}
        s = b.run(filt=filt, **p)
        ok = s["# Trades"] >= 8                     # too few trades = noise
        sharpe[idx] = s["Sharpe Ratio"] if ok else np.nan
        sqn[idx] = s["SQN"] if ok else np.nan
    return sharpe, sqn


def pick(scores):
    idx = np.unravel_index(np.nanargmax(scores), scores.shape)
    return {k: GRID[k][i] for k, i in zip(GRID, idx)}


def plateau(scores):
    filled = np.nan_to_num(scores, nan=np.nanmin(scores))
    return uniform_filter(filled, size=3, mode="nearest")


# ---------------------------------------------------------------- walk-forward
def stats_from_equity(eq, n_trades):
    r = eq.pct_change().dropna()
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (1 / yrs) - 1
    dd = (eq / eq.cummax() - 1).min()
    return {"Return %": (eq.iloc[-1] / eq.iloc[0] - 1) * 100, "CAGR %": cagr * 100,
            "Sharpe": r.mean() / r.std() * np.sqrt(252), "Max DD %": dd * 100,
            "Calmar": cagr / -dd if dd else np.nan, "Trades": n_trades,
            "Exposure %": None}


def main():
    data = se.load_gold()
    first_test = data.index[0] + pd.DateOffset(years=TRAIN_YEARS)
    test_starts = pd.date_range(first_test, data.index[-1], freq=pd.DateOffset(years=TEST_YEARS))
    print(f"Out-of-sample period: {first_test.date()} -> {data.index[-1].date()} "
          f"({len(test_starts)} walk-forward steps)\n")

    methods = ["fixed", "wf_sharpe", "wf_sqn", "wf_plateau"]
    curves = {(f, m): [] for f in FILTERS for m in methods}
    trades = {(f, m): 0 for f in FILTERS for m in methods}
    exposure = {(f, m): [] for f in FILTERS for m in methods}
    chosen = []

    for ts in test_starts:
        te = min(ts + pd.DateOffset(years=TEST_YEARS), data.index[-1] + pd.Timedelta(days=1))
        train = data[(data.index >= ts - pd.DateOffset(years=TRAIN_YEARS)) & (data.index < ts)]
        i0 = data.index.searchsorted(ts)
        test = data.iloc[max(0, i0 - WARMUP): data.index.searchsorted(te)]
        for f in FILTERS:
            sharpe, sqn = grid_scores(train, f)
            params = {"fixed": DEFAULT, "wf_sharpe": pick(sharpe),
                      "wf_sqn": pick(sqn), "wf_plateau": pick(plateau(sharpe))}
            for m, p in params.items():
                s = bt(test).run(filt=f, trade_from=ts, **p)
                eq = s["_equity_curve"].Equity
                eq = eq[eq.index >= ts]
                curves[(f, m)].append(eq / eq.iloc[0])
                trades[(f, m)] += s["# Trades"]
                exposure[(f, m)].append((s["_equity_curve"].index >= ts).sum()
                                        and s["Exposure Time [%]"])
                if m != "fixed":
                    chosen.append({"year": ts.year, "filter": f, "method": m, **p})
        print(f"  step {ts.date()} done")

    rows = {}
    for key, parts in curves.items():
        # chain yearly curves into one equity line
        eq, level = [], 1.0
        for p in parts:
            eq.append(p * level)
            level = eq[-1].iloc[-1]
        eq = pd.concat(eq)
        eq = eq[~eq.index.duplicated()] * CASH
        rows[key] = stats_from_equity(eq, trades[key])
    bh = data.Close[data.index >= first_test]
    rows[("buy&hold", "-")] = stats_from_equity(bh / bh.iloc[0] * CASH, 1)

    res = pd.DataFrame(rows).T.drop(columns="Exposure %").astype(float)
    res.index.names = ["filter", "params"]
    print("\nOUT-OF-SAMPLE RESULTS (walk-forward, sorted by Sharpe)")
    print(res.sort_values("Sharpe", ascending=False).round(2).to_string())

    ch = pd.DataFrame(chosen)
    print("\nParameters chosen each year (walk-forward):")
    print(ch.pivot_table(index=["filter", "method"], columns="year",
                         values=["ema_period", "st_period", "st_mult"], aggfunc="first")
          .round(1).to_string())

    # ------------------------------------------------ final: params to use live
    print("\nParameters for LIVE (optimized on the most recent "
          f"{TRAIN_YEARS} years, per filter):")
    last = data[data.index >= data.index[-1] - pd.DateOffset(years=TRAIN_YEARS)]
    for f in FILTERS:
        sharpe, sqn = grid_scores(last, f)
        print(f"  {f:6s}  sharpe-best={pick(sharpe)}  plateau-best={pick(plateau(sharpe))}  "
              f"sqn-best={pick(sqn)}")


if __name__ == "__main__":
    main()
