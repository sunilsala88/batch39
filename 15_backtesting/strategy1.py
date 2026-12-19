from pathlib import Path

import pandas as pd
import yfinance as yf
from backtesting import Backtest, Strategy
from backtesting.lib import crossover
from backtesting.test import SMA

DATA_FILE = Path(__file__).parent / "nifty_10y.csv"


def load_nifty():
    """Load NIFTY 50 daily data from CSV, or download 10 years if the CSV is missing."""
    if DATA_FILE.exists():
        return pd.read_csv(DATA_FILE, index_col="Date", parse_dates=True)

    df = yf.download("^NSEI", period="10y", interval="1d", auto_adjust=True, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.dropna()
    df.index.name = "Date"
    df.to_csv(DATA_FILE)
    return df


class SmaCross(Strategy):
    fast = 30
    slow = 50

    def init(self):
        close = self.data.Close
        self.sma_fast = self.I(SMA, close, self.fast)
        self.sma_slow = self.I(SMA, close, self.slow)

    def next(self):
        # 30 SMA crosses above 50 SMA -> go long
        if crossover(self.sma_fast, self.sma_slow):
            if not self.position:
                self.buy()
        # 30 SMA crosses below 50 SMA -> close the long
        elif crossover(self.sma_slow, self.sma_fast):
            if self.position:
                self.position.close()


if __name__ == "__main__":
    data = load_nifty()[["Open", "High", "Low", "Close", "Volume"]]

    bt = Backtest(
        data,
        SmaCross,
        cash=1_000_000,      # needs to exceed one NIFTY "unit" (~26,000)
        commission=0.0005,   # 0.05% per trade
        trade_on_close=False,  # signal on today's close, fill at next day's open
        exclusive_orders=True,
        finalize_trades=True,  # close any open trade at the end so it counts in stats
    )

    stats = bt.run()
    print(stats)
    print("\nTrades:")
    print(stats["_trades"][["EntryTime", "ExitTime", "EntryPrice", "ExitPrice", "PnL", "ReturnPct"]])

    bt.plot(filename=str(Path(__file__).parent / "sma_cross_30_50.html"), open_browser=False)
