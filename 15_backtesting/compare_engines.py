"""Compare backtesting.py vs backtrader vs vectorbt on the same 30/50 SMA crossover.

1. Trade-by-trade comparison (dates, prices, size, PnL)
2. Each library's own reported metrics
3. Both equity curves scored with ONE common set of formulas
"""
import warnings

import backtrader as bt
import vectorbt as vbt
import numpy as np
import pandas as pd
from backtesting import Backtest

import strategy1
import strategy1_backtrader

warnings.filterwarnings("ignore")
pd.set_option("display.width", 200)

CASH, COMM = 1_000_000, 0.0005
data = strategy1.load_nifty()[["Open", "High", "Low", "Close", "Volume"]]

# ---------------------------------------------------------------- backtesting.py
bp = Backtest(data, strategy1.SmaCross, cash=CASH, commission=COMM,
              exclusive_orders=True, finalize_trades=True).run()
bp_eq = bp["_equity_curve"].Equity
bp_tr = bp["_trades"]
bp_trades = pd.DataFrame({
    "entry": bp_tr.EntryTime.dt.date, "exit": bp_tr.ExitTime.dt.date,
    "entry_px": bp_tr.EntryPrice, "exit_px": bp_tr.ExitPrice,
    "size": bp_tr.Size, "pnl": bp_tr.PnL, "ret_pct": bp_tr.ReturnPct * 100,
})


# ---------------------------------------------------------------- backtrader
class Recorder(strategy1_backtrader.SmaCross):
    """Same strategy, but records fills instead of printing."""
    def __init__(self):
        super().__init__()
        self.fills = []

    def notify_order(self, order):
        if order.status == order.Completed:
            self.fills.append((self.data.datetime.date(0), order.isbuy(),
                               order.executed.price, abs(order.executed.size),
                               order.executed.comm))
        if order.status in (order.Completed, order.Canceled, order.Margin, order.Rejected):
            self.order = None

    def notify_trade(self, trade):
        pass


cerebro = bt.Cerebro()
cerebro.adddata(bt.feeds.PandasData(dataname=data))
cerebro.addstrategy(Recorder)
cerebro.broker.setcash(CASH)
cerebro.broker.setcommission(commission=COMM)
cerebro.addanalyzer(bt.analyzers.TimeReturn, _name="tr", timeframe=bt.TimeFrame.Days)
cerebro.addanalyzer(bt.analyzers.Returns, _name="returns", tann=252)
cerebro.addanalyzer(bt.analyzers.DrawDown, _name="dd")
cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name="sharpe",
                    timeframe=bt.TimeFrame.Days, annualize=True, riskfreerate=0.0)
cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="ta")
strat = cerebro.run()[0]

bt_eq = CASH * (1 + pd.Series(strat.analyzers.tr.get_analysis())).cumprod()
bt_eq.index = pd.to_datetime(bt_eq.index)

rows, fills = [], strat.fills
last_close, last_date = data.Close.iloc[-1], data.index[-1].date()
for i in range(0, len(fills), 2):
    ed, _, epx, size, ecomm = fills[i]
    if i + 1 < len(fills):
        xd, _, xpx, _, xcomm = fills[i + 1]
    else:  # still open at end -> mark at last close (like finalize_trades)
        xd, xpx, xcomm = f"{last_date} (open)", last_close, last_close * size * COMM
    pnl = (xpx - epx) * size - ecomm - xcomm
    rows.append(dict(entry=ed, exit=xd, entry_px=epx, exit_px=xpx, size=size,
                     pnl=pnl, ret_pct=pnl / (epx * size) * 100))
bt_trades = pd.DataFrame(rows)

# ---------------------------------------------------------------- vectorbt
close, open_ = data.Close, data.Open
fast_ma, slow_ma = vbt.MA.run(close, 30), vbt.MA.run(close, 50)
vb = vbt.Portfolio.from_signals(
    close,
    fast_ma.ma_crossed_above(slow_ma).shift(1, fill_value=False),
    fast_ma.ma_crossed_below(slow_ma).shift(1, fill_value=False),
    price=open_, init_cash=CASH, fees=COMM, size=float("inf"), size_granularity=1, freq="1D")
vb_stats = vb.stats(settings=dict(year_freq="252D"))
vb_eq = vb.value()
vr = vb.trades.records_readable
vb_trades = pd.DataFrame({
    "entry": vr["Entry Timestamp"].dt.date, "exit": vr["Exit Timestamp"].dt.date,
    "entry_px": vr["Avg Entry Price"], "exit_px": vr["Avg Exit Price"],
    "size": vr["Size"], "pnl": vr["PnL"], "ret_pct": vr["Return"] * 100,
})

# ---------------------------------------------------------------- 1. trades
print("=" * 100)
print("1. TRADE-BY-TRADE")
print("=" * 100)
cmp = pd.DataFrame({
    "entry": bp_trades.entry.values,
    "entry_px bp": bp_trades.entry_px.values, "entry_px bt": bt_trades.entry_px.values,
    "size bp": bp_trades["size"].values, "size bt": bt_trades["size"].values,
    "size vb": vb_trades["size"].values,
    "pnl bp": bp_trades.pnl.values.round(0), "pnl bt": bt_trades.pnl.values.round(0),
    "pnl vb": vb_trades.pnl.values.round(0),
    "ret% bp": bp_trades.ret_pct.values.round(2), "ret% bt": bt_trades.ret_pct.values.round(2),
    "ret% vb": vb_trades.ret_pct.values.round(2),
})
print(cmp.drop(columns=["entry_px bp", "entry_px bt"]).to_string(index=False))
print(f"\nSame entry dates : {(bp_trades.entry.values == bt_trades.entry.values).all()}")
print(f"Same entry prices: {np.allclose(bp_trades.entry_px, bt_trades.entry_px) and np.allclose(bp_trades.entry_px, vb_trades.entry_px)}")
print(f"Same exit prices (first 19 trades): {np.allclose(bp_trades.exit_px[:-1], bt_trades.exit_px[:-1]) and np.allclose(bp_trades.exit_px[:-1], vb_trades.exit_px[:-1])}")
print(f"Last trade exit px  bp {bp_trades.exit_px.iloc[-1]:.2f} | bt {bt_trades.exit_px.iloc[-1]:.2f} | vb {vb_trades.exit_px.iloc[-1]:.2f}")
print(f"Avg size bp/bt   : {(bp_trades['size'] / bt_trades['size']).mean():.4f}x   |   size bp == vb: {np.allclose(bp_trades['size'], vb_trades['size'])}")

# ---------------------------------------------------------------- 2. own metrics
ta = strat.analyzers.ta.get_analysis()
bt_closed = ta.total.closed
own = pd.DataFrame({
    "backtesting.py": {
        "Final equity": bp["Equity Final [$]"], "Return %": bp["Return [%]"],
        "CAGR / Ann. return %": bp["CAGR [%]"], "Sharpe": bp["Sharpe Ratio"],
        "Max DD %": bp["Max. Drawdown [%]"], "# Trades": bp["# Trades"],
        "Win rate %": bp["Win Rate [%]"], "Profit factor": bp["Profit Factor"],
        "Buy & Hold %": bp["Buy & Hold Return [%]"],
    },
    "backtrader": {
        "Final equity": cerebro.broker.getvalue(),
        "Return %": (cerebro.broker.getvalue() / CASH - 1) * 100,
        "CAGR / Ann. return %": strat.analyzers.returns.get_analysis()["rnorm100"],
        "Sharpe": strat.analyzers.sharpe.get_analysis()["sharperatio"],
        "Max DD %": -strat.analyzers.dd.get_analysis().max.drawdown,
        "# Trades": bt_closed, "Win rate %": ta.won.total / bt_closed * 100,
        "Profit factor": ta.won.pnl.total / abs(ta.lost.pnl.total),
        "Buy & Hold %": (data.Close.iloc[-1] / data.Close.iloc[0] - 1) * 100,
    },
    "vectorbt": {
        "Final equity": vb_stats["End Value"], "Return %": vb_stats["Total Return [%]"],
        "CAGR / Ann. return %": np.nan,  # not in vectorbt's stats()
        "Sharpe": vb_stats["Sharpe Ratio"], "Max DD %": -vb_stats["Max Drawdown [%]"],
        "# Trades": vb_stats["Total Closed Trades"], "Win rate %": vb_stats["Win Rate [%]"],
        "Profit factor": vb_stats["Profit Factor"],
        "Buy & Hold %": vb_stats["Benchmark Return [%]"],
    },
})
print("\n" + "=" * 100)
print("2. EACH LIBRARY'S OWN METRICS")
print("=" * 100)
print(own.round(2).to_string())


# ---------------------------------------------------------------- 3. common formulas
def common_metrics(eq, trades):
    eq = eq.dropna()
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    daily = eq.pct_change().dropna()
    dd = eq / eq.cummax() - 1
    wins, losses = trades.ret_pct[trades.ret_pct > 0], trades.ret_pct[trades.ret_pct <= 0]
    return {
        "Final equity": eq.iloc[-1],
        "Return %": (eq.iloc[-1] / eq.iloc[0] - 1) * 100,
        "CAGR %": ((eq.iloc[-1] / eq.iloc[0]) ** (1 / years) - 1) * 100,
        "Sharpe (daily, x sqrt252)": daily.mean() / daily.std() * np.sqrt(252),
        "Max DD %": dd.min() * 100,
        "# Trades": len(trades),
        "Win rate %": len(wins) / len(trades) * 100,
        "Profit factor (Rs PnL)": trades.pnl[trades.pnl > 0].sum() / abs(trades.pnl[trades.pnl <= 0].sum()),
        "Profit factor (% returns)": wins.sum() / abs(losses.sum()),
        "Avg win %": wins.mean(), "Avg loss %": losses.mean(),
    }


common = pd.DataFrame({"backtesting.py": common_metrics(bp_eq, bp_trades),
                       "backtrader": common_metrics(bt_eq, bt_trades),
                       "vectorbt": common_metrics(vb_eq, vb_trades)})
fb = 49  # first bar where SMA50 exists
common.loc["Buy & Hold % (from day 1)"] = (data.Close.iloc[-1] / data.Close.iloc[0] - 1) * 100
common.loc["Buy & Hold % (from SMA50 warm-up)"] = (data.Close.iloc[-1] / data.Close.iloc[fb] - 1) * 100
print("\n" + "=" * 100)
print("3. SAME FORMULAS APPLIED TO ALL THREE")
print("=" * 100)
print(common.round(2).to_string())
