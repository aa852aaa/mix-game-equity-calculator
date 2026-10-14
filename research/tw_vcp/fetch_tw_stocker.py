"""從 voidful/tw_stocker 下載 5 分 K，聚合成日 K。

只取 4 碼、非 00 開頭的普通股（上市）。每檔下載後立刻聚合、刪除原始檔。
輸出：<out_dir>/<ticker>.csv，欄位 Date,Open,High,Low,Close,Volume,Dividends,Splits,Bars
（Dividends / Splits 是當日除息金額 / 分割比例，vcp.load_daily 用它們還原價格）

注意：這份資料只涵蓋 2024-02 ~ 2026-04、只有上市股（無上櫃），收盤價為最後一根 5 分 K 的收盤
（可能不含 13:30 集合競價）。長期驗證請改用 fetch_yfinance.py。
"""
import argparse
import json
import os
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

BASE = "https://raw.githubusercontent.com/voidful/tw_stocker/main/"


def to_daily(raw_path: str) -> pd.DataFrame:
    df = pd.read_csv(raw_path)
    ts = pd.to_datetime(df["Datetime"], utc=True).dt.tz_convert("Asia/Taipei")
    df["TS"] = ts
    df["Date"] = ts.dt.date
    # 原始檔有重複的時間戳（同一根 K 出現多次），不去重的話成交量會被重複計算
    df = df.sort_values("TS").drop_duplicates("TS", keep="last")
    for col in ("Dividends", "Stock Splits"):
        if col not in df:
            df[col] = 0.0
    g = df.groupby("Date")
    out = pd.DataFrame({
        "Open": g["Open"].first(),
        "High": g["High"].max(),
        "Low": g["Low"].min(),
        "Close": g["Close"].last(),
        "Volume": g["Volume"].sum(),
        "Dividends": g["Dividends"].max(),
        "Splits": g["Stock Splits"].max(),
        "Bars": g.size(),
    })
    out.index.name = "Date"
    return out


def work(ticker: str, raw_dir: str, out_dir: str) -> str:
    out_path = os.path.join(out_dir, f"{ticker}.csv")
    if os.path.exists(out_path):
        return "skip"
    raw_path = os.path.join(raw_dir, f"{ticker}.csv")
    try:
        urllib.request.urlretrieve(f"{BASE}data/{ticker}.csv", raw_path)
        to_daily(raw_path).to_csv(out_path)
        return "ok"
    except Exception as e:  # noqa: BLE001
        return f"err {e}"
    finally:
        if os.path.exists(raw_path):
            os.remove(raw_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--raw", required=True, help="暫存原始檔的資料夾")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    os.makedirs(a.raw, exist_ok=True)
    with urllib.request.urlopen(BASE + "data/manifest.json") as r:
        manifest = json.load(r)
    tickers = [f["ticker"] for f in manifest["files"]
               if f["frequency"] == "intraday" and len(f["ticker"]) == 4
               and f["ticker"].isdigit() and not f["ticker"].startswith("00")]
    print(f"{len(tickers)} tickers", flush=True)
    with ThreadPoolExecutor(a.workers) as ex:
        for i, (t, r) in enumerate(zip(tickers, ex.map(lambda t: work(t, a.raw, a.out), tickers))):
            if r != "ok" and r != "skip":
                print(t, r, file=sys.stderr, flush=True)
            if i % 100 == 0:
                print(i, flush=True)


if __name__ == "__main__":
    main()
