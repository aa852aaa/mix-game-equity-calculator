# 快速上手（Wei 專屬）

> 5 分鐘從 0 到能跑算 equity
> Python 學齡 < 6 個月也能搞定

---

## ✅ 已完成的步驟（Claude 已幫你做）

1. ✅ 建好 `D:/Mix Game Master/equity_calculator/` 目錄
2. ✅ 建好 venv（虛擬環境）：`.venv/`
3. ✅ 安裝好 PokerKit + click + rich + pytest
4. ✅ 寫好 9 款遊戲的程式碼

**所以你只要學會「怎麼跑」就好。**

---

## 🎬 第一次跑（30 秒）

打開 PowerShell 或 CMD，貼上：

```cmd
cd "D:/Mix Game Master/equity_calculator"
.venv\Scripts\python.exe -m poker_equity.cli nlhe --p1 AsAd --p2 KsKd
```

你應該看到：
```
       NLHE equity
┌────────┬──────┬───────┬──────┬───────┐
│ Player │ Hand │ Win % │ Tie %│ Lose %│
├────────┼──────┼───────┼──────┼───────┤
│ P1     │ AsAd │ 82.53 │ 0.66 │ 16.81 │
├────────┼──────┼───────┼──────┼───────┤
│ P2     │ KsKd │ 16.81 │ 0.66 │ 82.53 │
└────────┴──────┴───────┴──────┴───────┘
       10,000 trials · 4.31s
```

🎉 **這就是經典 AA vs KK preflop equity**（標準答案 81.71%/17.82%）

---

## 📋 9 款命令速查

| 你想算什麼？ | 命令 |
|---|---|
| **NLHE** | `... nlhe --p1 AsAd --p2 KsKd` |
| **LHE** | `... lhe --p1 AsKs --p2 QcQd --board JsTd2c` |
| **PLO** | `... plo --p1 AsKsQsJs --p2 AcAdKcKd` |
| **LO8** | `... lo8 --p1 As2s3c4c --p2 KsKdQsQd --board 5h6d8c` |
| **Razz** | `... razz --p1 "(2c3d)Ah" --p2 "(KsQs)Js"` |
| **Stud** | `... stud --p1 "(AsAd)Ac" --p2 "(KhKd)Kc"` |
| **Stud8** | `... stud8 --p1 "(KsKd)Kc" --p2 "(As2d)3c"` |
| **27td** | `... 27td --p1 2c3d4s5h7c --p2 AsAdAhKcKd --draws-left 3` |
| **27sd** | `... 27sd --p1 2c3d4s7hKh --p2 AsAdAhKcKd --draws-left 1` |

`...` = `.venv\Scripts\python.exe -m poker_equity.cli`

---

## 💡 快速 tips

### 1. 看單一遊戲的詳細 help
```cmd
.venv\Scripts\python.exe -m poker_equity.cli nlhe --help
.venv\Scripts\python.exe -m poker_equity.cli stud --help
```

### 2. 加 `--json` 拿到 JSON 結果（給 AI 用 / script 解析）
```cmd
.venv\Scripts\python.exe -m poker_equity.cli nlhe --p1 AsKs --p2 QcQd --json
```

### 3. 加 `--trials 100000` 提升精度（慢 10 倍）
```cmd
.venv\Scripts\python.exe -m poker_equity.cli nlhe --p1 AsKs --p2 QcQd --trials 100000
```

### 4. 加 `--seed 42` 結果可重現
```cmd
.venv\Scripts\python.exe -m poker_equity.cli nlhe --p1 AsKs --p2 QcQd --seed 42
```

### 5. 跑全部測試
```cmd
.venv\Scripts\python.exe -m pytest -v
```

---

## 🃏 Card 寫法

| 類型 | 例 |
|---|---|
| 黑桃 A | `As` |
| 紅心 K | `Kh` |
| 方塊 Q | `Qd` |
| 梅花 J | `Jc` |
| 10 | **`Tc`**（不是 `10c`）|

連寫：`AsKs` = 黑桃 A + 黑桃 K
PLO（4 張）：`AsKsQsJs`
Stud 暗牌+明牌：`(AsKs)Qc` ← 括號內是暗牌，外面是明牌

---

## 🆘 出錯了怎麼辦

### 「'10c' is not a valid card」
→ 用 `Tc`，10 在撲克裡寫 `T`

### 「PLO 必為 4 張」
→ PLO 每人 4 張手牌，不是 2 張

### 「重複牌」
→ 兩個玩家不能拿同張牌（檢查每張）

### 中文亂碼
→ 我已經修了 UTF-8。如果還是亂碼，跑 `chcp 65001` 切 console 為 UTF-8

### 命令找不到
→ 確認你 `cd` 到 `D:/Mix Game Master/equity_calculator/` 了

---

## 📚 想深入了解

- `README.md` - 完整說明
- `docs/examples.md` - 9 款各 5+ 範例
- `docs/card_format.md` - Card 格式完整規範
- `docs/api_for_ai.md` - 給 AI 用的 JSON API
- `PLAN.md` - 開發計畫（給開發者看）

---

## 🤖 給 Claude AI 用

直接在 prompt 裡告訴 Claude：

> 「在 D:/Mix Game Master/equity_calculator 跑 `poker-equity nlhe --p1 AsKs --p2 QcQd --json`，告訴我 P1 的 win rate」

Claude Code 會：
1. Bash 跑命令
2. 解析 JSON
3. 回你 win rate

詳細 schema 在 `docs/api_for_ai.md`。
