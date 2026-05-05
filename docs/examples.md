# 實戰範例集（9 款全部）

> 每個範例可直接 copy 跑。
> 進入專案目錄後執行：`cd "D:/Mix Game Master/equity_calculator"`

---

## 1. NLHE — No-Limit Hold'em

### 經典 AA vs KK preflop
```bash
.venv/Scripts/python.exe -m poker_equity.cli nlhe --p1 AsAd --p2 KsKd
```
預期：AA win ≈ 82%、KK win ≈ 17%、tie ≈ 1%（標準 81.71%/17.82%）

### Coin flip：AKs vs QQ
```bash
.venv/Scripts/python.exe -m poker_equity.cli nlhe --p1 AsKs --p2 QcQd
```
預期：AKs win ≈ 46%、QQ win ≈ 54%

### Flop equity：AKs 在 broadway 板上 vs QQ
```bash
.venv/Scripts/python.exe -m poker_equity.cli nlhe --p1 AsKs --p2 QcQd --board JsTs2c
```
預期：用窮舉 990 種 turn+river

### 三人桌
```bash
.venv/Scripts/python.exe -m poker_equity.cli nlhe --p1 AsAd --p2 KsKd --p3 QsQd
```

### JSON 輸出（給 AI / script）
```bash
.venv/Scripts/python.exe -m poker_equity.cli nlhe --p1 AsAd --p2 KsKd --json
```

---

## 2. LHE — Limit Hold'em

LHE 的 equity 與 NLHE 完全一致（下注結構不影響 equity）：
```bash
.venv/Scripts/python.exe -m poker_equity.cli lhe --p1 AsKs --p2 QcQd --board JsTd2c
```

---

## 3. PLO — Pot-Limit Omaha

### Premium AAKKds vs QQJJds
```bash
.venv/Scripts/python.exe -m poker_equity.cli plo --p1 AsAhKsKh --p2 QcQdJcJd
```
預期：AAKKds 大幅領先（~70%）

### River 完整時用窮舉
```bash
.venv/Scripts/python.exe -m poker_equity.cli plo --p1 AsKsQsJs --p2 AcAdKcKd --board JhTh2c8d7d
```
預期：trials=1（已決勝負）、瞬間完成

---

## 4. LO8 — Limit / Pot-Limit Omaha Hi-Lo 8/B

### Nut low + decent high vs all-high
```bash
.venv/Scripts/python.exe -m poker_equity.cli lo8 --p1 As2s3c4c --p2 KsKdQsQd --board 5h6d8c
```
預期：P1 大量 scoop / lo_only、P2 hi_only

### Board 沒低牌 → low 不 qualify
```bash
.venv/Scripts/python.exe -m poker_equity.cli lo8 --p1 As2s3c4c --p2 KsKdQsQd --board KhQhJh
```
預期：所有 lo_only=0、winner 拿全池

---

## 5. Razz

### A-2-3 vs K-Q-J on third street
```bash
.venv/Scripts/python.exe -m poker_equity.cli razz --p1 "(2c3d)Ah" --p2 "(KsQs)Js" --trials 5000
```
預期：A23 win ≈ 70%+

### 簡寫格式 vs 明確旗標（兩者等價）
```bash
# 簡寫
.venv/Scripts/python.exe -m poker_equity.cli razz --p1 "(2c3d)4h" --p2 "(AsKd)Qc"

# 明確
.venv/Scripts/python.exe -m poker_equity.cli razz --p1-down "2c3d" --p1-up "4h" --p2-down "AsKd" --p2-up "Qc"
```

---

## 6. Stud — Seven Card Stud (high)

### Rolled-up AAA vs rolled-up KKK
```bash
.venv/Scripts/python.exe -m poker_equity.cli stud --p1 "(AsAd)Ac" --p2 "(KhKd)Kc"
```
預期：AAA win ≈ 70%（標準 PokerStove ~71%）

### High pair vs random draw
```bash
.venv/Scripts/python.exe -m poker_equity.cli stud --p1 "(AsAd)Kc" --p2 "(2c4d)8h"
```

---

## 7. Stud8 — Stud Hi-Lo 8/B

### KKK pair vs A-2-3 low draw
```bash
.venv/Scripts/python.exe -m poker_equity.cli stud8 --p1 "(KsKd)Kc" --p2 "(As2d)3c"
```
預期：P1 大量 hi_only、P2 大量 lo_only、雙方 equity ≈ 50/50（理論上）

### 多人池 quartering 風險
```bash
.venv/Scripts/python.exe -m poker_equity.cli stud8 --p1 "(As2c)3d" --p2 "(Ad4h)5h" --p3 "(KsKd)Kc"
```
預期：P1 + P2 都有 low → 出現 quartered_lo

---

## 8. 27td — Limit 2-7 Triple Draw

### Pat Number One (7-5-4-3-2) vs trip A
```bash
.venv/Scripts/python.exe -m poker_equity.cli 27td --p1 2c3d4s5h7c --p2 AsAdAhKcKd --draws-left 3
```
預期：P1 win ≈ 99%（已成 nuts）

### 1-card draw to 7 vs hopeful
```bash
.venv/Scripts/python.exe -m poker_equity.cli 27td --p1 2c3d4s7hKh --p2 5c6d8sJhAc --draws-left 3
```

### 不同 policy 看差異
```bash
.venv/Scripts/python.exe -m poker_equity.cli 27td --p1 2c3d4s5hKc --p2 AsAdAhKsKd --draws-left 3 --policy basic
.venv/Scripts/python.exe -m poker_equity.cli 27td --p1 2c3d4s5hKc --p2 AsAdAhKsKd --draws-left 3 --policy heuristic
```
預期：兩者 equity 不同（policy 影響大）

---

## 9. 27sd — NL 2-7 Single Draw

### Phil Ivey-style 4-to-7 draw
```bash
.venv/Scripts/python.exe -m poker_equity.cli 27sd --p1 2c3d4s7hKh --p2 AsAdAhKcKd --draws-left 1
```

### Pat 8-low vs 4-card draw
```bash
.venv/Scripts/python.exe -m poker_equity.cli 27sd --p1 2c3d4s5h8c --p2 2h3c4d6sKh --draws-left 1
```

---

## 🤖 給 AI 用：JSON 範例集

每個命令加 `--json` 即可。
範例：

```bash
# 拿到 AKs vs QQ 的 equity 給 LLM 解析
result=$(.venv/Scripts/python.exe -m poker_equity.cli nlhe --p1 AsKs --p2 QcQd --json)
echo "$result"
```

回傳：
```json
{
  "game": "nlhe",
  "trials": ...,
  "exact": ...,
  "elapsed_seconds": ...,
  "seed": null,
  "results": [
    {"player": "p1", "hand": "AsKs", "win": ..., "tie": ..., "lose": ...},
    {"player": "p2", "hand": "QcQd", "win": ..., "tie": ..., "lose": ...}
  ]
}
```

詳細 schema 見 `api_for_ai.md`。

---

## 💡 速度與精度

| 場景 | 預設 trials | 模式 | 耗時 |
|---|---|---|---|
| NLHE preflop | 10K | Monte Carlo | < 1s |
| NLHE flop（board 已 3 張）| 自動窮舉 1081 種 | Exact | < 1s |
| NLHE turn（board 已 4 張）| 自動窮舉 46 種 | Exact | 瞬間 |
| NLHE river（board 已 5 張）| 1 trial | Exact | 瞬間 |
| PLO preflop | 10K | Monte Carlo | ~30s |
| PLO flop | 自動窮舉 ~990 | Exact | ~1s |
| Razz / Stud（third street）| 10K | Monte Carlo | ~5s |
| Stud8（third street）| 10K | Monte Carlo | ~10s |
| 27td preflop | 10K | Monte Carlo | ~1s |

加 `--trials 100000` 提升精度（約 10 倍時間）。

---

## ❓ 常見錯誤

```bash
# ❌ 錯：用 10c
poker-equity nlhe --p1 10c --p2 ...
# ✅ 對：用 Tc
poker-equity nlhe --p1 Tc... --p2 ...

# ❌ 錯：PLO 給 2 張
poker-equity plo --p1 AsKs --p2 ...
# ✅ 對：PLO 給 4 張
poker-equity plo --p1 AsKsQsJs --p2 ...

# ❌ 錯：兩家拿到同張
poker-equity nlhe --p1 AsKs --p2 AsQd  # As 重複
# ✅ 對：唯一卡片
poker-equity nlhe --p1 AsKs --p2 AhQd
```
