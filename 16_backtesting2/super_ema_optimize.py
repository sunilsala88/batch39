"""Walk-forward check for the Supertrend + EMA gold strategy.

1. Split the 15y of data: first 70% = in-sample (train), last 30% = out-of-sample (test)
2. Optimize EMA period, Supertrend period and multiplier on train (maximize Sharpe)
3. Run the best parameters, untouched, on test and compare with the default parameters
"""
import warnings

import pandas as pd
from backtesting import Backtest

import super_ema as se

warnings.filterwarnings("ignore")
pd.set_option("display.width", 200)

CASH, COMM = 100_000, 0.0005
TRAIN_FRAC = 0.70
WARMUP = 250            # bars of history given to the test run so indicators are ready


class SuperEmaWF(se.SuperEma):
    """Same strategy, but no trades before `trade_from` (used to skip the warm-up bars)."""
    trade_from = None

    def next(self):
        if self.trade_from is not None and self.data.index[-1] < self.trade_from:
            return
        super().next()


def run(data, **params):
    bt = Backtest(data, SuperEmaWF, cash=CASH, commission=COMM,
                  exclusive_orders=True, finalize_trades=True)
    return bt, bt.run(**params)


KEYS = ["Return [%]", "Buy & Hold Return [%]", "CAGR [%]", "Sharpe Ratio",
        "Max. Drawdown [%]", "# Trades", "Win Rate [%]", "Profit Factor", "Exposure Time [%]"]

if __name__ == "__main__":
    data = se.load_gold()
    split = int(len(data) * TRAIN_FRAC)
    train = data.iloc[:split]
    test_start = data.index[split]
    test = data.iloc[split - WARMUP:]          # warm-up history + test period

    print(f"Train: {train.index[0].date()} -> {train.index[-1].date()}  ({len(train)} bars)")
    print(f"Test : {test_start.date()} -> {data.index[-1].date()}  ({len(data) - split} bars)\n")

    # ------------------------------------------------------------ optimize on train
    bt_train = Backtest(train, SuperEmaWF, cash=CASH, commission=COMM,
                        exclusive_orders=True, finalize_trades=True)
    best, heatmap = bt_train.optimize(
        ema_period=[5, 10, 15, 20, 30, 40, 50, 75, 100, 150, 200],
        st_period=range(7, 22, 2),
        st_mult=[1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0],
        maximize="Sharpe Ratio",
        return_heatmap=True,
    )
    # ignore combos with too few trades to be meaningful
    trades_ok = best["# Trades"] >= 15
    print("Top 10 parameter sets on TRAIN (by Sharpe):")
    print(heatmap.sort_values(ascending=False).head(10).round(3).to_string(), "\n")

    s = best._strategy
    opt = dict(ema_period=s.ema_period, st_period=s.st_period, st_mult=s.st_mult)
    default = dict(ema_period=50, st_period=10, st_mult=3.0)
    print(f"Optimal: {opt}  (train trades: {best['# Trades']}{'' if trades_ok else '  <-- low!'})\n")

    # ------------------------------------------------------------ evaluate
    rows = {}
    rows["Train - optimal"] = best
    rows["Train - default"] = bt_train.run(**default)
    bt_test, rows["Test - optimal"] = run(test, trade_from=test_start, **opt)
    _, rows["Test - default"] = run(test, trade_from=test_start, **default)

    table = pd.DataFrame({k: v[KEYS] for k, v in rows.items()}).T
    # buy & hold on the test slice should start at test_start, not at the warm-up
    bh = (data.Close.iloc[-1] / data.Close.iloc[split] - 1) * 100
    table.loc[["Test - optimal", "Test - default"], "Buy & Hold Return [%]"] = bh
    print(table.astype(float).round(2).to_string())

    bt_test.plot(filename="super_ema_test.html", open_browser=False,
                 plot_return=False)
