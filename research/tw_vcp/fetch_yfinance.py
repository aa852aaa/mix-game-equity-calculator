"""用 yfinance 抓台股（上市 .TW + 上櫃 .TWO）長期日 K，給 backtest.py 用。

在自己電腦執行（需可連 Yahoo Finance 與 isin.twse.com.tw）：
    pip install yfinance pandas lxml
    python fetch_yfinance.py --out data_yf --start 2010-01-01

注意：Yahoo 只有「現在還掛牌」的股票，下市股不在裡面 → 有存活者偏差，回測結果會偏樂觀。
（此腳本未在建立它的環境中實際連線測試過）
"""
import argparse
import io
import os
import time

import pandas as pd
import requests

ISIN_URL = "https://isin.twse.com.tw/isin/C_public.jsp?strMode={mode}"  # 2=上市, 4=上櫃


def list_tickers() -> list[str]:
    out = []
    for mode, suffix in ((2, ".TW"), (4, ".TWO")):
        html = requests.get(ISIN_URL.format(mode=mode), timeout=30).content.decode("big5", "ignore")
        df = pd.read_html(io.StringIO(html), header=0)[0]
        col = df.columns[0]  # 「有價證券代號及名稱」，例如 "2330　台積電"
        codes = df[col].astype(str).str.split("　").str[0].str.strip()
        codes = codes[codes.str.fullmatch(r"[1-9]\d{3}")]  # 4 碼普通股，排除 ETF / 權證
        out += [c + suffix for c in codes]
    return sorted(set(out))


def main():
    import yfinance as yf

    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", default="2010-01-01")
    ap.add_argument("--tickers", help="自訂代號清單檔（每行一個，如 2330.TW），預設抓全部上市櫃")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tickers = open(a.tickers).read().split() if a.tickers else list_tickers()
    print(f"{len(tickers)} tickers")
    for i, t in enumerate(tickers):
        path = os.path.join(a.out, t.split(".")[0] + ".csv")
        if os.path.exists(path):
            continue
        try:
            h = yf.Ticker(t).history(start=a.start, auto_adjust=False, actions=True)
        except Exception as e:  # noqa: BLE001
            print(t, "error", e)
            continue
        if h.empty:
            continue
        h.index = h.index.tz_localize(None).normalize()
        h = h.rename(columns={"Stock Splits": "Splits"})
        h.index.name = "Date"
        h[["Open", "High", "Low", "Close", "Volume", "Dividends", "Splits"]].to_csv(path)
        if i % 50 == 0:
            print(i, t)
        time.sleep(0.3)


if __name__ == "__main__":
    main()
