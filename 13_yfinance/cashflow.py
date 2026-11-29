import pandas as pd
import yfinance as yf

pd.set_option("display.max_rows", None)
pd.set_option("display.width", 200)

# Reliance Industries on NSE
reliance = yf.Ticker("RELIANCE.NS")

annual_cf = reliance.cashflow              # annual cash flow statement
quarterly_cf = reliance.quarterly_cashflow  # quarterly cash flow statement

print("Annual cash flow (INR):")
print(annual_cf)

print("\nQuarterly cash flow (INR):")
print(quarterly_cf)

annual_cf.to_csv("reliance_cashflow_annual.csv")
quarterly_cf.to_csv("reliance_cashflow_quarterly.csv")
