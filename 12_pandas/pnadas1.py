# Fetch the "Nifty 50" screen from screener.in into a pandas DataFrame
import io
import time
import requests
import pandas as pd

url = "https://www.screener.in/screens/281185/nifty-50/"
headers = {"User-Agent": "Mozilla/5.0"}   # website blocks requests without a browser-like header

all_pages = []
page = 1
while True:
    response = requests.get(url, params={"page": page}, headers=headers, timeout=20)
    table = pd.read_html(io.StringIO(response.text))[0]   # first table on the page

    # keep only real company rows (S.No. like "1.", "2." ...); drops the median/summary row
    table = table[table["S.No."].astype(str).str.match(r"^\d+\.$")]
    if table.empty:
        break

    all_pages.append(table)
    print(f"page {page}: {len(table)} rows")
    page += 1
    time.sleep(1)   # be polite to the website

df = pd.concat(all_pages, ignore_index=True)

# tidy up: S.No. as a number, use it as the index
df["S.No."] = df["S.No."].str.rstrip(".").astype(int)
df = df.set_index("S.No.")

print(df.shape)
print(df.head(10))
print(df)

df.to_csv("nifty50_screener.csv")
