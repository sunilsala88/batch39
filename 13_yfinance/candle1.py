from datetime import datetime, timedelta, timezone

import pandas as pd
import yfinance as yf

# Yahoo only keeps 1-minute data for the last ~30 days,
# and allows max ~8 days per request -> fetch in 7-day chunks.
ticker = "BTC-USD"
end = datetime.now(timezone.utc)
start = end - timedelta(days=29)

chunks = []
chunk_start = start
while chunk_start < end:
    chunk_end = min(chunk_start + timedelta(days=7), end)
    df = yf.download(ticker, start=chunk_start, end=chunk_end, interval="1m",
                     multi_level_index=False, progress=False)
    chunks.append(df)
    chunk_start = chunk_end

data = pd.concat(chunks)
data = data[~data.index.duplicated()].sort_index()

print(data.head())
print(data.tail())
print(f"Rows: {len(data)}  |  From {data.index[0]} to {data.index[-1]}")
print(data)
data.to_csv("btc_1m_max.csv")
