"""
Scrape the Piotroski Scan screen from screener.in
    https://www.screener.in/screens/2/piotroski-scan/

Only the first page (25 rows) is fetched: screener.in's robots.txt disallows
the paginated URLs (?page=, ?limit=, ?sort=). For the full result list use the
site's own "Export" button (requires a free login).

Libraries (installed in .venv): requests, beautifulsoup4, lxml, pandas
"""
import re

import pandas as pd
import requests
from bs4 import BeautifulSoup

URL = "https://www.screener.in/screens/2/piotroski-scan/"
HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                         "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"}


def to_number(text):
    """'1,09,282' -> 109282.0, '-43%' -> -43.0, '' -> NaN"""
    cleaned = text.replace(",", "").replace("%", "").strip()
    try:
        return float(cleaned)
    except ValueError:
        return float("nan")


def scrape_screen(url=URL):
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "lxml")

    table = soup.select_one("table")
    if table is None:
        raise RuntimeError("No results table found on the page")

    header_row = table.find("tr")
    columns = [th.get_text(" ", strip=True) for th in header_row.find_all("th")]

    records = []
    for tr in table.find_all("tr"):
        cells = tr.find_all("td")
        if len(cells) != len(columns):      # skips repeated header rows
            continue
        values = [td.get_text(" ", strip=True) for td in cells]
        row = dict(zip(columns, values))
        link = tr.select_one("a[href^='/company/']")
        if link:
            row["Symbol"] = link["href"].strip("/").split("/")[1]
            row["URL"] = "https://www.screener.in" + link["href"]
        records.append(row)

    df = pd.DataFrame(records)
    df["S.No."] = df["S.No."].str.rstrip(".").astype(int)
    numeric_cols = [c for c in columns if c not in ("S.No.", "Company")]
    for col in numeric_cols:
        df[col] = df[col].map(to_number)

    total = re.search(r"(\d+)\s+results found", soup.get_text(" "))
    total = int(total.group(1)) if total else None
    return df, total


if __name__ == "__main__":
    df, total = scrape_screen()
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", None)
    print(f"Scraped {len(df)} rows (screen has {total} results in total; page 1 only)")
    print(df.drop(columns=["URL"]).to_string(index=False))

    df.to_csv("piotroski_scan.csv", index=False)
    print("\nSaved to piotroski_scan.csv")
