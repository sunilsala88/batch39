"""Reliance Industries cash flow from free sources.

Indian companies publish cash flow only half-yearly (Sep) and annually (Mar),
so true quarterly cash flow does not exist. This script gets:
  1. Half-yearly cash flow from NSE filings (niftyterminal)
  2. 12 years of annual cash flow summary (Screener.in)
"""
import asyncio
from io import StringIO

import niftyterminal as nt
import pandas as pd
import requests
from bs4 import BeautifulSoup

pd.set_option("display.width", 250)
CRORE = 1e7


# ---------- 1. NSE filings via niftyterminal (half-yearly) ----------
async def fetch_nse_cashflow(symbol):
    return await nt.get_stock_cash_flow(symbol, consolidated=True)


def to_row(cf):
    op, inv, fin = cf["operating"], cf["investing"], cf["financing"]
    return {
        "Operating Cash Flow": op["net_cash"],
        "Capex (PPE purchase)": -inv["purchase_ppe"],
        "Free Cash Flow": op["net_cash"] - inv["purchase_ppe"],
        "Investing Cash Flow": inv["net_cash"],
        "Financing Cash Flow": fin["net_cash"],
        "Dividends Paid": -fin["dividends_paid"],
        "Interest Paid": -fin["interest_paid"],
        "Net Change in Cash": cf["net_increase_decrease"],
        "End Cash Position": cf["cash_at_end"],
    }


data = asyncio.run(fetch_nse_cashflow("RELIANCE"))
# Filings are cumulative: Sep = H1 (Apr-Sep), Mar = full year (Apr-Mar)
filings = {pd.to_datetime(f["quarter_ended"]): to_row(f["cash_flow"]) for f in data["filings"]}
cum = pd.DataFrame(filings).sort_index(axis=1)

half = {}
for date in cum.columns:
    fy = date.year + 1 if date.month == 9 else date.year
    if date.month == 9:
        half[f"H1 FY{fy % 100} (Apr-Sep {date.year})"] = cum[date]
    else:
        h1_date = pd.Timestamp(year=date.year - 1, month=9, day=30)
        if h1_date in cum.columns:  # H2 = full year - H1 (except balance items)
            h2 = cum[date] - cum[h1_date]
            h2["End Cash Position"] = cum.loc["End Cash Position", date]
            half[f"H2 FY{fy % 100} (Oct {date.year - 1}-Mar {date.year})"] = h2

half_df = (pd.DataFrame(half) / CRORE).round(0)
print("Half-yearly consolidated cash flow (Rs crore) - source: NSE filings\n")
print(half_df.to_string())
half_df.to_csv("reliance_cashflow_half_yearly.csv")

# ---------- 2. Screener.in (annual, ~12 years) ----------
html = requests.get(
    "https://www.screener.in/company/RELIANCE/consolidated/",
    headers={"User-Agent": "Mozilla/5.0"}, timeout=30,
).text
table = BeautifulSoup(html, "lxml").find("section", id="cash-flow").find("table")
annual = pd.read_html(StringIO(str(table)))[0]
annual = annual.rename(columns={annual.columns[0]: "Item"}).set_index("Item")
annual.index = annual.index.str.replace("+", "").str.strip()
print("\nAnnual consolidated cash flow (Rs crore) - source: Screener.in\n")
print(annual.to_string())
annual.to_csv("reliance_cashflow_annual_screener.csv")
