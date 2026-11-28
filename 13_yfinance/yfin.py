import yfinance as yf

# Fetch 10 years of daily candles (OHLCV) for Tesla
data = yf.download("TSLA", period="10y", interval="1d", auto_adjust=True, multi_level_index=False)

print(data.head())
print(data.tail())
print(f"Rows: {len(data)}  |  From {data.index[0].date()} to {data.index[-1].date()}")

print(data)
# Save to CSV
data.to_csv("tsla_10y_daily.csv")
