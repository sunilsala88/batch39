"""
Finviz stock screener: S&P 500, Technology sector, Mega cap ($200bln and more),
Overview view. Uses https://github.com/lit26/finvizfinance

Library (installed in .venv): finvizfinance
"""
import pandas as pd
from finvizfinance.screener.overview import Overview

FILTERS = {
    "Index": "S&P 500",
    "Sector": "Technology",
    "Market Cap.": "Mega ($200bln and more)",
}

screener = Overview()
screener.set_filter(filters_dict=FILTERS)
df = screener.screener_view(order="Ticker", verbose=0)

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", None)
print(f"{len(df)} stocks")
print(df.to_string(index=False))

df.to_csv("finviz_sp500_tech_mega.csv", index=False)
