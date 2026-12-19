import yfinance as yf
import pandas as pd

TICKER = "^NSEI"  # NIFTY 50 index on Yahoo Finance

# 10 years of daily OHLCV data
df = yf.download(TICKER, period="10y", interval="1d", auto_adjust=True, progress=False)

# yfinance returns MultiIndex columns (Price, Ticker) -> flatten to Open/High/Low/Close/Volume
if isinstance(df.columns, pd.MultiIndex):
    df.columns = df.columns.get_level_values(0)

df = df.dropna()
df.index.name = "Date"

print(df.head())
print(df.tail())
print(f"\nRows: {len(df)}  |  From {df.index[0].date()} to {df.index[-1].date()}")


