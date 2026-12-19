"""30/50 SMA crossover on NIFTY 50 using backtrader.

Same rules as strategy1.py (backtesting.py version):
  - 30 SMA crosses above 50 SMA -> go long with (almost) all cash
  - 30 SMA crosses below 50 SMA -> close the long
  - signal on today's close, fill at next day's open
  - cash 10,00,000, commission 0.05% per trade
"""
from pathlib import Path

import backtrader as bt
import pandas as pd

from strategy1 import load_nifty

HERE = Path(__file__).parent


class SmaCross(bt.Strategy):
    params = dict(fast=30, slow=50)

    def __init__(self):
        sma_fast = bt.ind.SMA(self.data.close, period=self.p.fast)
        sma_slow = bt.ind.SMA(self.data.close, period=self.p.slow)
        self.cross = bt.ind.CrossOver(sma_fast, sma_slow)  # +1 up-cross, -1 down-cross
        self.order = None

    def next(self):
        if self.order:  # an order is already pending
            return

        if not self.position and self.cross[0] > 0:
            # whole units only; keep a 2% buffer in case tomorrow opens higher
            size = int(self.broker.getcash() * 0.98 / self.data.close[0])
            if size > 0:
                self.order = self.buy(size=size)
        elif self.position and self.cross[0] < 0:
            self.order = self.close()

    def notify_order(self, order):
        if order.status in (order.Completed, order.Canceled, order.Margin, order.Rejected):
            if order.status != order.Completed:
                print(f"{self.data.datetime.date(0)}  order failed: {order.getstatusname()}")
            self.order = None

    def notify_trade(self, trade):
        if trade.isclosed:
            entry = bt.num2date(trade.dtopen).date()
            exit_ = bt.num2date(trade.dtclose).date()
            print(f"{entry} -> {exit_}  entry {trade.price:10.2f}  PnL {trade.pnlcomm:12.2f}")


if __name__ == "__main__":
    df = load_nifty()[["Open", "High", "Low", "Close", "Volume"]]

    cerebro = bt.Cerebro()
    cerebro.adddata(bt.feeds.PandasData(dataname=df))
    cerebro.addstrategy(SmaCross)
    cerebro.broker.setcash(1_000_000)
    cerebro.broker.setcommission(commission=0.0005)

    cerebro.addanalyzer(bt.analyzers.Returns, _name="returns", tann=252)
    cerebro.addanalyzer(bt.analyzers.DrawDown, _name="dd")
    cerebro.addanalyzer(bt.analyzers.SharpeRatio, _name="sharpe",
                        timeframe=bt.TimeFrame.Days, annualize=True, riskfreerate=0.0)
    cerebro.addanalyzer(bt.analyzers.TradeAnalyzer, _name="trades")

    start_value = cerebro.broker.getvalue()
    print("Closed trades:")
    strat = cerebro.run()[0]
    end_value = cerebro.broker.getvalue()

    ta = strat.analyzers.trades.get_analysis()
    closed = ta.total.get("closed", 0)
    won = ta.won.total if closed else 0
    gross_won = ta.won.pnl.total if won else 0.0
    gross_lost = abs(ta.lost.pnl.total) if closed - won else 0.0
    buy_hold = (df.Close.iloc[-1] / df.Close.iloc[0] - 1) * 100

    print("\n=========== backtrader results ===========")
    print(f"Period              : {df.index[0].date()} -> {df.index[-1].date()}")
    print(f"Start value         : {start_value:,.2f}")
    print(f"Final value         : {end_value:,.2f}")
    print(f"Return [%]          : {(end_value / start_value - 1) * 100:.2f}")
    print(f"Buy & Hold [%]      : {buy_hold:.2f}")
    print(f"CAGR [%]            : {strat.analyzers.returns.get_analysis()['rnorm100']:.2f}")
    print(f"Sharpe (ann.)       : {strat.analyzers.sharpe.get_analysis()['sharperatio']:.2f}")
    print(f"Max Drawdown [%]    : {-strat.analyzers.dd.get_analysis().max.drawdown:.2f}")
    print(f"Closed trades       : {closed}  (open at end: {ta.total.get('open', 0)})")
    print(f"Win rate [%]        : {won / closed * 100 if closed else 0:.2f}")
    print(f"Profit factor       : {gross_won / gross_lost if gross_lost else float('inf'):.2f}")

    # save chart (price + SMAs + trades + equity) to PNG
    import matplotlib
    matplotlib.use("Agg")
    fig = cerebro.plot(style="candlestick", iplot=False, volume=False)[0][0]
    fig.set_size_inches(16, 9)
    fig.savefig(HERE / "sma_cross_30_50_backtrader.png", dpi=110)
    print(f"\nChart saved to {HERE / 'sma_cross_30_50_backtrader.png'}")
