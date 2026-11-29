import pandas as pd

pd.set_option("display.max_columns", None)  # show all columns
pd.set_option("display.width", 200)

# Read 1-minute BTC data, using Datetime as a proper datetime index
data = pd.read_csv("btc_1m_max.csv", index_col="Datetime", parse_dates=True)

print(data)

# Resample 1-minute candles to 5-minute candles
data_5m = data.resample("60min").agg({
    "Open": "first",   # first price of the 5 minutes
    "High": "max",     # highest price in the 5 minutes
    "Low": "min",      # lowest price in the 5 minutes
    "Close": "last",   # last price of the 5 minutes
    "Volume": "sum",   # total volume in the 5 minutes
}).dropna()            # drop 5-min slots that had no 1-min candles

print(data_5m)
data_5m.to_csv("btc_5m.csv")
