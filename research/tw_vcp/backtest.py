"""驗證 Minervini 趨勢樣板 + VCP 在台股是否有效。

三個問題、三層比較：
1. 台股有沒有出現 VCP？→ 統計符合趨勢樣板的股票數、偵測到的 VCP 次數，並畫圖人工抽查。
2. VCP 突破後有沒有超額報酬？→ 和同期等權大盤比（市場調整後報酬）。
3. 超額報酬是 VCP 造成的，還是只是「強勢股 + 突破」本身？→ 和兩個對照組比：
   - trend_breakout：同樣符合趨勢樣板，但只要突破 20 日高點、不要求 VCP
   - any_breakout：任何流動性足夠的股票突破 20 日高點
   三組用完全相同的進出場規則。

用法：
    python backtest.py --data <日K資料夾> --out <輸出資料夾> [--grid] [--charts 12]
"""
from __future__ import annotations

import argparse
import glob
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np
import pandas as pd

import vcp

KINDS = ("vcp", "trend_breakout", "any_breakout")
_DATA: dict[str, pd.DataFrame] = {}


def load_all(data_dir: str) -> dict[str, pd.DataFrame]:
    out = {}
    for f in sorted(glob.glob(os.path.join(data_dir, "*.csv"))):
        t = os.path.splitext(os.path.basename(f))[0]
        df = vcp.load_daily(f)
        if len(df) >= 230:
            out[t] = df
    return out


def equal_weight_index(data: dict[str, pd.DataFrame]) -> pd.Series:
    rets = pd.DataFrame({t: df["Close"].pct_change() for t, df in data.items()})
    rets = rets.clip(-0.11, 0.11)  # 擋掉資料錯誤造成的極端值（台股漲跌幅 10%）
    return (1 + rets.mean(axis=1).fillna(0)).cumprod()


def _init(data, ew):
    _DATA.clear()
    _DATA.update(data)
    _DATA["__ew__"] = ew


def _run_one(args):
    ticker, kind, p = args
    return vcp.run_ticker(_DATA[ticker], ticker, p, kind, _DATA["__ew__"])


ENTRY_RANGE: tuple = (None, None)


def run(data, ew, kind, p, workers):
    jobs = [(t, kind, p) for t in data]
    with ProcessPoolExecutor(workers, initializer=_init, initargs=(data, ew)) as ex:
        res = ex.map(_run_one, jobs, chunksize=8)
        trades = [r for lst in res for r in lst]
    tr = pd.DataFrame(trades)
    lo, hi = ENTRY_RANGE
    if not tr.empty and lo:
        tr = tr[tr["entry_date"] >= pd.Timestamp(lo)]
    if not tr.empty and hi:
        tr = tr[tr["entry_date"] <= pd.Timestamp(hi)]
    return tr


# ---------------------------------------------------------------- 統計

def cluster_bootstrap_ci(values: pd.Series, clusters: pd.Series, n=2000, seed=0):
    """以進場月份為群集做 bootstrap：同一個月的訊號高度相關，不能當獨立樣本。"""
    df = pd.DataFrame({"v": values, "c": clusters}).dropna()
    if df.empty:
        return np.nan, np.nan
    groups = [g["v"].to_numpy() for _, g in df.groupby("c")]
    rng = np.random.default_rng(seed)
    means = []
    for _ in range(n):
        pick = rng.integers(0, len(groups), len(groups))
        allv = np.concatenate([groups[i] for i in pick])
        means.append(allv.mean())
    return np.percentile(means, 2.5), np.percentile(means, 97.5)


def summarize(tr: pd.DataFrame, horizons) -> dict:
    if tr.empty:
        return {"N": 0}
    r = tr["ret"]
    wins, losses = r[r > 0], r[r <= 0]
    ex = r - tr["bench_ret"]
    lo, hi = cluster_bootstrap_ci(ex, tr["entry_date"].dt.to_period("M"))
    out = {
        "N": len(tr),
        "股票數": tr["ticker"].nunique(),
        "勝率": (r > 0).mean(),
        "平均報酬": r.mean(),
        "中位數報酬": r.median(),
        "平均獲利": wins.mean() if len(wins) else np.nan,
        "平均虧損": losses.mean() if len(losses) else np.nan,
        "賺賠比": (wins.mean() / -losses.mean()) if len(wins) and len(losses) else np.nan,
        "獲利因子": (wins.sum() / -losses.sum()) if len(losses) and losses.sum() < 0 else np.nan,
        "平均持有天數": tr["hold"].mean(),
        "同期大盤": tr["bench_ret"].mean(),
        "超額報酬": ex.mean(),
        "超額95%CI": f"[{lo:+.2%}, {hi:+.2%}]",
        "超額中位數": ex.median(),
        "去掉最好1筆的超額": ex.drop(ex.idxmax()).mean() if len(ex.dropna()) > 1 else np.nan,
        "停損出場比例": (tr["reason"] == "stop").mean(),
    }
    for h in horizons:
        if f"fwd{h}" in tr:
            out[f"{h}日超額"] = (tr[f"fwd{h}"] - tr[f"bfwd{h}"]).mean()
    return out


def fmt_table(rows: dict[str, dict]) -> str:
    df = pd.DataFrame(rows).T
    pct_cols = [c for c in df.columns if c in ("勝率", "平均報酬", "中位數報酬", "平均獲利", "平均虧損",
                                               "同期大盤", "超額報酬", "停損出場比例",
                                               "超額中位數", "去掉最好1筆的超額") or c.endswith("日超額")]
    for c in df.columns:
        if c in pct_cols:
            df[c] = df[c].map(lambda v: f"{v:+.2%}" if pd.notna(v) else "")
        elif c in ("賺賠比", "獲利因子", "平均持有天數"):
            df[c] = df[c].map(lambda v: f"{v:.2f}" if pd.notna(v) else "")
    return df.to_markdown()


# ---------------------------------------------------------------- 發生頻率

def occurrence_stats(data, p) -> tuple[dict, pd.DataFrame]:
    """每天有幾檔符合趨勢樣板、幾檔處於 VCP 形態（同一檔連續多天算一次）。"""
    tt_days, setups = 0, []
    daily_tt = {}
    for t, df in data.items():
        d = vcp.add_indicators(df, p)
        sh = vcp.swing_highs(d["High"].to_numpy(), p.swing_w)
        prev = None
        for i in np.flatnonzero(d["trend_ok"].to_numpy()):
            tt_days += 1
            daily_tt[d.index[i]] = daily_tt.get(d.index[i], 0) + 1
            st = vcp.detect_vcp(d, i, sh, p)
            if st is not None:
                key = (st.base_start, round(st.pivot, 4))
                if key != prev:
                    setups.append({"ticker": t, "date": d.index[i], "pivot": st.pivot,
                                   "depths": st.depths, "base_start": d.index[st.base_start]})
                prev = key
    tt_series = pd.Series(daily_tt).sort_index()
    return {
        "股票數": len(data),
        "趨勢樣板 股票-日數": tt_days,
        "平均每天符合趨勢樣板檔數": tt_series.mean() if len(tt_series) else 0,
        "獨立 VCP 形態數": len(setups),
        "出現過 VCP 的股票數": len({s["ticker"] for s in setups}),
    }, pd.DataFrame(setups)


# ---------------------------------------------------------------- 圖

def plot_setups(data, trades: pd.DataFrame, p, out_dir: str, n: int):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for f in font_manager.findSystemFonts():
        if "wqy" in f.lower() or "noto" in f.lower() and "cjk" in f.lower():
            font_manager.fontManager.addfont(f)
            plt.rcParams["font.family"] = font_manager.FontProperties(fname=f).get_name()
            break
    os.makedirs(out_dir, exist_ok=True)
    sample = trades.sample(min(n, len(trades)), random_state=1) if len(trades) else trades
    for _, tr in sample.iterrows():
        df = vcp.add_indicators(data[tr["ticker"]], p)
        i = df.index.get_loc(tr["entry_date"])
        j = df.index.get_loc(tr["exit_date"])
        lo, hi = max(0, i - 130), min(len(df), j + 15)
        d = df.iloc[lo:hi]
        fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True,
                                     gridspec_kw={"height_ratios": [3, 1]})
        x = np.arange(len(d))
        a1.vlines(x, d["Low"], d["High"], color="#888", lw=0.8)
        a1.plot(x, d["Close"], color="#222", lw=1)
        for m, c in (("ma50", "#1f77b4"), ("ma150", "#ff7f0e"), ("ma200", "#d62728")):
            a1.plot(x, d[m], color=c, lw=0.8, label=m)
        a1.axhline(tr["pivot"], color="green", ls="--", lw=0.8, label="pivot")
        a1.axvline(i - lo, color="green", lw=0.8, label="entry")
        a1.axvline(j - lo, color="red", lw=0.8, label="exit")
        a1.set_title(f"{tr['ticker']}  進場 {tr['entry_date']:%Y-%m-%d}  回檔 {tr['depths']}  "
                     f"報酬 {tr['ret']:+.1%} ({tr['reason']})")
        a1.legend(fontsize=7, loc="upper left")
        a2.bar(x, d["Volume"], color="#999")
        a2.plot(x, d["vol50"], color="#1f77b4", lw=0.8)
        ticks = x[::20]
        a2.set_xticks(ticks, [d.index[k].strftime("%y-%m-%d") for k in ticks])
        fig.tight_layout()
        fig.savefig(os.path.join(out_dir, f"{tr['ticker']}_{tr['entry_date']:%Y%m%d}.png"), dpi=90)
        plt.close(fig)


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--grid", action="store_true", help="跑參數敏感度")
    ap.add_argument("--charts", type=int, default=0, help="隨機畫幾張 VCP 交易圖供人工檢查")
    ap.add_argument("--entry-mode", default="close", choices=("close", "stop"))
    ap.add_argument("--entry-from", help="只統計此日期（含）之後進場的交易，例如 2019-01-01（樣本外驗證用）")
    ap.add_argument("--entry-to", help="只統計此日期（含）之前進場的交易")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    global ENTRY_RANGE
    ENTRY_RANGE = (a.entry_from, a.entry_to)

    data = load_all(a.data)
    ew = equal_weight_index(data)
    p = vcp.Params(entry_mode=a.entry_mode)
    first = min(df.index[0] for df in data.values())
    last = max(df.index[-1] for df in data.values())
    lines = [f"# 台股 VCP 驗證報告\n",
             f"- 資料：{len(data)} 檔，{first:%Y-%m-%d} ~ {last:%Y-%m-%d}",
             f"- 進場模式：{p.entry_mode}；停損 {p.max_loss:.0%}；最長持有 {p.max_hold} 天；"
             f"跌破 50 日線出場；成本 {vcp.ROUND_TRIP_COST:.3%}/趟",
             f"- 統計的進場期間：{a.entry_from or '最早'} ~ {a.entry_to or '最晚'}",
             f"- 同期等權大盤（全樣本）報酬：{ew.iloc[-1] / ew.loc[ew.index >= ew.index[200]].iloc[0] - 1:+.1%}"
             f"（從第 200 個交易日起算，即可以開始產生訊號的時間）\n"]

    occ, setups = occurrence_stats(data, p)
    setups.to_csv(os.path.join(a.out, "vcp_setups.csv"), index=False)
    lines.append("## 1. 發生頻率\n")
    lines += [f"- {k}：{v:,.1f}" if isinstance(v, float) else f"- {k}：{v:,}" for k, v in occ.items()]
    lines.append("")

    rows, all_trades = {}, {}
    for kind in KINDS:
        tr = run(data, ew, kind, p, a.workers)
        all_trades[kind] = tr
        tr.to_csv(os.path.join(a.out, f"trades_{kind}.csv"), index=False)
        rows[kind] = vcp_summary = summarize(tr, p.horizons)
        print(kind, vcp_summary.get("N"), flush=True)
    lines.append("## 2. 三組比較（相同進出場規則）\n")
    lines.append(fmt_table(rows))
    lines.append("\n超額報酬 = 交易報酬（含成本）− 同期間等權大盤報酬；CI 以進場月份為群集 bootstrap。\n")

    tr = all_trades["vcp"]
    if not tr.empty:
        lines.append("## 3. VCP 細分\n")
        sub = {}
        for n_c, g in tr.groupby(tr["n_contr"].clip(upper=4)):
            sub[f"收縮 {n_c}{'+' if n_c == 4 else ''} 次"] = summarize(g, p.horizons)
        for y, g in tr.groupby(tr["entry_date"].dt.to_period("Q")):
            sub[str(y)] = summarize(g, p.horizons)
        lines.append(fmt_table(sub))
        lines.append("")

    if a.grid:
        lines.append("## 4. 參數敏感度（VCP 組）\n")
        lines.append("若只有某一組參數有效、鄰近參數就失效，多半是過度配適。\n")
        grid = {}
        for max_last in (0.06, 0.10, 0.15):
            for vol in (0.6, 0.75, None):
                for min_c in (2, 3):
                    q = replace(p, max_last=max_last, vol_dry_ratio=vol, min_contractions=min_c)
                    g = run(data, ew, "vcp", q, a.workers)
                    key = f"last≤{max_last:.0%} vol≤{vol if vol else '不限'} 收縮≥{min_c}"
                    grid[key] = summarize(g, p.horizons)
                    print(key, grid[key].get("N"), flush=True)
        keep = ["N", "勝率", "平均報酬", "超額報酬", "超額95%CI", "超額中位數", "去掉最好1筆的超額", "獲利因子"]
        lines.append(fmt_table({k: {c: v.get(c) for c in keep} for k, v in grid.items()}))
        lines.append("")

    if a.charts and not tr.empty:
        plot_setups(data, tr, p, os.path.join(a.out, "charts"), a.charts)
        lines.append(f"## 5. 人工抽查\n\n隨機抽 {a.charts} 筆 VCP 交易畫圖於 `charts/`，"
                     "請肉眼確認偵測到的確實是「回檔逐次變淺、量縮」的形態。\n")

    with open(os.path.join(a.out, "report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
