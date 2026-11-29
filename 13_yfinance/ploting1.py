import pandas as pd
from lightweight_charts import Chart  # Python wrapper for TradingView's Lightweight Charts

# Read hourly Reliance data
data = pd.read_csv("/Users/algo_trading_2026/batch39/13_yfinance/reliance_1h.csv", index_col="Datetime", parse_dates=True)
print(data)

# Lightweight Charts wants a 'time' column plus open/high/low/close/volume.
# It shows times as-is, so drop the timezone to keep the Indian market times (09:15 ... 15:15).
df = data.copy()
df.index = df.index.tz_localize(None)
df = df.reset_index().rename(columns={"Datetime": "time"})
df.columns = df.columns.str.lower()
# The library assumes nanosecond timestamps; newer pandas reads CSVs as microseconds,
# which would put every candle on the wrong date. Force nanoseconds.
df["time"] = df["time"].astype("datetime64[ns]")

if __name__ == "__main__":
    chart = Chart(width=1400, height=750, title="Reliance Industries (RELIANCE.NS) - 1 hour")
    chart.legend(visible=True)       # shows O/H/L/C values as you hover
    chart.watermark("RELIANCE.NS 1H")
    chart.set(df)                    # candles + volume (gaps for nights/weekends are skipped)
    chart.show(block=True)           # opens a desktop window; close it to end the script
