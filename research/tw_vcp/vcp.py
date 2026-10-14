"""Minervini 趨勢樣板 + VCP（波動收縮形態）偵測與交易模擬。

全部計算只用「當天收盤以前」的資料（無未來函數）：
- 擺盪高點用左右各 `swing_w` 根確認，所以第 i 根的高點要到第 i+swing_w 根收盤才算成立。
- 第 t 天收盤偵測到形態 → 最早第 t+1 天進場。
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

# 台股交易成本：手續費 0.1425% x 2 + 證交稅 0.3%（未計券商折扣）
ROUND_TRIP_COST = 0.001425 * 2 + 0.003


# ---------------------------------------------------------------- 資料

def load_daily(path: str) -> pd.DataFrame:
    """讀日 K，依 Dividends / Splits 欄位做向前還原（只影響價格，不影響漲跌停判斷用的原始報酬）。"""
    df = pd.read_csv(path, parse_dates=["Date"]).set_index("Date").sort_index()
    df = df[(df["Volume"] > 0) & (df["Close"] > 0)].copy()
    factor = np.ones(len(df))
    if "Dividends" in df or "Splits" in df:
        div = df.get("Dividends", pd.Series(0.0, index=df.index)).fillna(0).to_numpy()
        spl = df.get("Splits", pd.Series(0.0, index=df.index)).fillna(0).to_numpy()
        close = df["Close"].to_numpy()
        f = np.ones(len(df))
        for i in range(1, len(df)):
            step = 1.0
            if div[i] > 0 and close[i - 1] > div[i]:
                step *= 1 - div[i] / close[i - 1]
            # Yahoo 的價格有時已經做過分割（配股）還原、有時沒有（tw_stocker 累積下載的舊資料）。
            # 只有當天真的出現對應幅度的跳空下跌，才視為未還原而補做。
            if spl[i] > 1 and close[i] / close[i - 1] - 1 < -0.5 * (1 - 1 / spl[i]):
                step /= spl[i]
            f[i] = step
        # 除權息日之前的價格乘上之後所有除權息因子的乘積
        factor = np.cumprod(f[::-1])[::-1]
        factor = np.append(factor[1:], 1.0)
    for c in ("Open", "High", "Low", "Close"):
        df[c] = df[c] * factor
    df["RawRet"] = df["Close"].pct_change()  # 還原後的報酬，近似漲跌幅
    return df


# ---------------------------------------------------------------- 參數

@dataclass
class Params:
    # 趨勢樣板（貼文中的條件）
    ma_rising_days: int = 21          # 200 日線至少向上一個月
    max_below_high: float = 0.25      # 距 52 週高點不超過 25%
    min_above_low: float | None = None  # Minervini 原版另有「高於 52 週低點 30%」，貼文沒提，預設不用
    # 流動性
    min_turnover: float = 3e7         # 20 日平均成交金額 >= 3000 萬
    # VCP
    swing_w: int = 5                  # 擺盪高點左右確認天數
    min_base: int = 15                # 整理至少 3 週
    max_base: int = 90                # 整理最多約 4.5 個月
    min_contractions: int = 2
    max_first: float = 0.40           # 第一次回檔不超過 40%
    max_last: float = 0.10            # 最後一次回檔不超過 10%
    min_depth: float = 0.02           # 中間的回檔小於 2% 視為雜訊、合併
    decreasing_tol: float = 0.0       # 後一次回檔 <= 前一次 * (1 + tol)
    vol_dry_ratio: float | None = 0.75  # 近 10 日均量 / 50 日均量 上限；None = 不檢查量縮
    # 進出場
    entry_mode: str = "close"         # "close": 收盤站上樞紐且量增才收盤買；"stop": 盤中觸價買
    breakout_vol_mult: float = 1.4    # close 模式：突破日量 >= 50 日均量 * 倍數
    max_loss: float = 0.08            # 停損最多 8%
    max_hold: int = 60                # 最長持有天數
    exit_below_ma50: bool = True      # 收盤跌破 50 日線出場
    horizons: tuple = field(default=(5, 10, 20, 60))


# ---------------------------------------------------------------- 指標

def add_indicators(df: pd.DataFrame, p: Params) -> pd.DataFrame:
    df = df.copy()
    c = df["Close"]
    df["ma50"] = c.rolling(50).mean()
    df["ma150"] = c.rolling(150).mean()
    df["ma200"] = c.rolling(200).mean()
    df["hi250"] = df["High"].rolling(250, min_periods=200).max()
    df["lo250"] = df["Low"].rolling(250, min_periods=200).min()
    df["vol50"] = df["Volume"].rolling(50).mean()
    df["vol10"] = df["Volume"].rolling(10).mean()
    df["turn20"] = (df["Close"] * df["Volume"]).rolling(20).mean()
    tt = (
        (c > df["ma50"]) & (df["ma50"] > df["ma150"]) & (df["ma150"] > df["ma200"])
        & (df["ma200"] > df["ma200"].shift(p.ma_rising_days))
        & (c >= (1 - p.max_below_high) * df["hi250"])
    )
    if p.min_above_low is not None:
        tt &= c >= (1 + p.min_above_low) * df["lo250"]
    df["trend_ok"] = tt & (df["turn20"] >= p.min_turnover)
    df["liquid"] = df["turn20"] >= p.min_turnover
    return df


def swing_highs(high: np.ndarray, w: int) -> np.ndarray:
    """回傳擺盪高點的索引（左右各 w 根內最高）。第 i 個要到 i+w 才確認。"""
    n = len(high)
    out = []
    for i in range(w, n - w):
        seg = high[i - w:i + w + 1]
        if high[i] == seg.max() and (not out or i - out[-1] > w):
            out.append(i)
    return np.array(out, dtype=int)


# ---------------------------------------------------------------- VCP

@dataclass
class Setup:
    t: int                 # 偵測日（收盤）
    base_start: int
    pivot: float           # 最後一段收縮的高點 = 突破價
    last_low: float        # 最後一段收縮的低點 = 停損參考
    depths: list
    highs: list


def detect_vcp(df: pd.DataFrame, t: int, sh: np.ndarray, p: Params) -> Setup | None:
    high = df["High"].to_numpy()
    low = df["Low"].to_numpy()
    s = max(0, t - p.max_base + 1)
    i0 = s + int(np.argmax(high[s:t + 1]))
    if t - i0 < p.min_base:
        return None  # 高點太近 = 還沒形成整理（或已經在創新高）
    hs = [i0] + [int(i) for i in sh if i0 < i and i + p.swing_w <= t]

    def contractions(hs):
        ends = hs[1:] + [t + 1]
        lows = [low[a:b].min() for a, b in zip(hs, ends)]
        depths = [1 - lo / high[h] for h, lo in zip(hs, lows)]
        return lows, depths

    # 合併：(a) 出現更低的低點 → 中間那個高點只是下跌途中的反彈；(b) 中間回檔太小 → 雜訊
    changed = True
    while changed and len(hs) > 1:
        changed = False
        lows, depths = contractions(hs)
        for k in range(len(hs) - 1):
            if lows[k + 1] < lows[k]:
                del hs[k + 1]
                changed = True
                break
            if depths[k] < p.min_depth:
                # 保留較高的那個高點（hs[0] 是整理區最高點，一定保留）
                del hs[k + 1 if high[hs[k + 1]] <= high[hs[k]] or k == 0 else k]
                changed = True
                break
    lows, depths = contractions(hs)
    if len(depths) < p.min_contractions:
        return None
    if depths[0] > p.max_first or depths[-1] > p.max_last:
        return None
    for a, b in zip(depths, depths[1:]):
        if b > a * (1 + p.decreasing_tol):
            return None
    pivot = high[hs[-1]]
    if df["Close"].iat[t] > pivot:
        return None
    if p.vol_dry_ratio is not None:
        if not df["vol10"].iat[t] <= p.vol_dry_ratio * df["vol50"].iat[t]:
            return None
    return Setup(t, i0, float(pivot), float(lows[-1]), [round(float(d), 4) for d in depths], hs)


def detect_breakout20(df: pd.DataFrame, t: int, p: Params) -> Setup | None:
    """對照組：20 日高點突破（不要求 VCP）。"""
    if t < 20:
        return None
    pivot = df["High"].iloc[t - 19:t + 1].max()
    if df["Close"].iat[t] > pivot:
        return None
    last_low = df["Low"].iloc[t - 9:t + 1].min()
    return Setup(t, t - 19, float(pivot), float(last_low), [], [])


# ---------------------------------------------------------------- 交易模擬

def _entry(df: pd.DataFrame, d: int, st: Setup, p: Params):
    o, h, l, c = (df[x].iat[d] for x in ("Open", "High", "Low", "Close"))
    if p.entry_mode == "stop":
        if h <= st.pivot:
            return None
        if h == l:  # 一字鎖漲停，買不到
            return None
        return max(o, st.pivot)
    # close 模式
    if c <= st.pivot or df["Volume"].iat[d] < p.breakout_vol_mult * df["vol50"].iat[d - 1]:
        return None
    if df["RawRet"].iat[d] >= 0.095 and c >= h:  # 收盤鎖漲停，買不到
        return None
    return c


def simulate(df: pd.DataFrame, signal_fn, p: Params, require_trend: bool, ticker: str,
             ew_close: pd.Series | None = None) -> list[dict]:
    """逐日掃描：前一天收盤有形態、今天突破就進場；持倉期間不重複進場。"""
    trades = []
    n = len(df)
    close = df["Close"].to_numpy()
    low = df["Low"].to_numpy()
    opn = df["Open"].to_numpy()
    ma50 = df["ma50"].to_numpy()
    trend = df["trend_ok"].to_numpy()
    liquid = df["liquid"].to_numpy()
    dates = df.index
    d = 201
    while d < n:
        t = d - 1
        ok = trend[t] if require_trend else liquid[t]
        st = signal_fn(t) if ok else None
        px = _entry(df, d, st, p) if st is not None else None
        if px is None:
            d += 1
            continue
        stop = max(st.last_low, px * (1 - p.max_loss))
        exit_px, exit_i, reason = None, None, None
        for j in range(d + 1, n):
            if opn[j] <= stop:
                exit_px, exit_i, reason = opn[j], j, "stop"
            elif low[j] <= stop:
                exit_px, exit_i, reason = stop, j, "stop"
            elif p.exit_below_ma50 and close[j] < ma50[j]:
                exit_px, exit_i, reason = close[j], j, "ma50"
            elif j - d >= p.max_hold:
                exit_px, exit_i, reason = close[j], j, "time"
            if exit_px is not None:
                break
        if exit_px is None:
            exit_px, exit_i, reason = close[-1], n - 1, "open"
        rec = {
            "ticker": ticker, "signal_date": dates[t], "entry_date": dates[d],
            "exit_date": dates[exit_i], "entry": px, "exit": exit_px, "reason": reason,
            "hold": exit_i - d, "ret": exit_px / px - 1 - ROUND_TRIP_COST,
            "pivot": st.pivot, "depths": st.depths, "n_contr": len(st.depths),
        }
        if ew_close is not None:
            e0, e1 = ew_close.get(dates[d]), ew_close.get(dates[exit_i])
            rec["bench_ret"] = (e1 / e0 - 1) if e0 and e1 else np.nan
        # 固定持有天數的報酬（從進場日收盤算起，和大盤同口徑比較）
        for hz in p.horizons:
            k = d + hz
            rec[f"fwd{hz}"] = close[k] / close[d] - 1 if k < n else np.nan
            if ew_close is not None and k < n:
                e0, e1 = ew_close.get(dates[d]), ew_close.get(dates[k])
                rec[f"bfwd{hz}"] = (e1 / e0 - 1) if e0 and e1 else np.nan
        trades.append(rec)
        d = exit_i + 1
    return trades


def run_ticker(df: pd.DataFrame, ticker: str, p: Params, kind: str,
               ew_close: pd.Series | None = None) -> list[dict]:
    df = add_indicators(df, p)
    if len(df) < 230:
        return []
    if kind == "vcp":
        sh = swing_highs(df["High"].to_numpy(), p.swing_w)
        return simulate(df, lambda t: detect_vcp(df, t, sh, p), p, True, ticker, ew_close)
    if kind == "trend_breakout":
        return simulate(df, lambda t: detect_breakout20(df, t, p), p, True, ticker, ew_close)
    if kind == "any_breakout":
        return simulate(df, lambda t: detect_breakout20(df, t, p), p, False, ticker, ew_close)
    raise ValueError(kind)
