# Mix Game Equity Calculator

> **目標**：為 WSOP Poker Players Championship（PPC）9 款遊戲提供 equity（勝率）計算
> **使用對象**：使用者（人類）+ Claude AI（透過 JSON 介面）
> **狀態**：✅ **v0.1 完成**：9 款全部可用（NLHE / LHE / PLO / LO8 / Stud / Stud8 / Razz / 27td / 27sd）

---

## 🎯 支援的 9 款遊戲
... (omitted for brevity in replace call, but I must provide exact literal text) ...


| # | 遊戲 | 簡稱（CLI 用）|
|---|---|---|
| 1 | Limit Hold'em | `lhe` |
| 2 | No-Limit Hold'em | `nlhe` |
| 3 | Pot-Limit Omaha | `plo` |
| 4 | Limit Omaha Hi-Lo 8-or-Better | `lo8` |
| 5 | Razz | `razz` |
| 6 | Seven Card Stud | `stud` |
| 7 | Seven Card Stud Hi-Lo 8-or-Better | `stud8` |
| 8 | Limit 2-7 Triple Draw | `27td` |
| 9 | NL 2-7 Single Draw | `27sd` |

---

## 🚀 安裝（**等實作完成後**）

```bash
cd "/path/to/equity_calculator"

# 建議建虛擬環境
python -m venv .venv
# Windows
.venv\Scripts\activate
# Mac/Linux
source .venv/bin/activate

# 安裝依賴
pip install -r requirements.txt
pip install -e .
```

---

## 📖 使用方式

### 人類 CLI 模式（彩色表格輸出）

```bash
# NLHE：AsKs vs QcQd 在 flop 後
poker-equity nlhe --p1 "AsKs" --p2 "QcQd" --board "JsTd2c"

# PLO：AsKsQsJs vs AcAdKcKd
poker-equity plo --p1 "AsKsQsJs" --p2 "AcAdKcKd"

# Razz：each player has 2 hole + 1 up card on third street
poker-equity razz --p1 "(AsKs)Qc" --p2 "(2c3c)4d"

# 2-7 Triple Draw（剩 3 次抽牌）
poker-equity 27td --p1 "2c3d4s7h8c" --p2 "AcAdAhAsKc" --draws-left 3
```

### AI / JSON 模式（給 Claude Code 等 agent 用）

加 `--json` flag：
```bash
poker-equity nlhe --p1 "AsKs" --p2 "QcQd" --json
```

輸出範例：
```json
{
  "game": "nlhe",
  "trials": 10000,
  "elapsed_seconds": 0.83,
  "results": [
    {"player": "p1", "hand": "AsKs", "win": 0.475, "tie": 0.012, "lose": 0.513},
    {"player": "p2", "hand": "QcQd", "win": 0.513, "tie": 0.012, "lose": 0.475}
  ]
}
```

詳細 JSON schema 見 `docs/api_for_ai.md`。

---

## 🃏 Card 字串格式

### 基本（Hold'em / Omaha / Draw）
- **Rank**：`2 3 4 5 6 7 8 9 T J Q K A`
- **Suit**：`s`（♠）/ `h`（♥）/ `d`（♦）/ `c`（♣）
- **單張**：`As`、`Tc`、`2h`
- **多張連寫**：`AsKs`、`AcKcQcJcTc`

### Stud 系列（明暗牌）
- 暗牌（hole cards）放括號：`(AsKs)`
- 明牌（up cards）接在後面：`(AsKs)QcJh4d`

完整格式規範見 `docs/card_format.md`。

---

## 🎮 各遊戲詳細參數

| 遊戲 | 必填 | 選填 |
|---|---|---|
| `nlhe` / `lhe` | `--p1 ... --p2 ...` | `--board "JsTd2c"`、`--p3` 到 `--p9` |
| `plo` / `lo8` | `--p1` 4 張、`--p2` 4 張 | `--board`、`--p3+` |
| `stud` / `stud8` / `razz` | `--p1 "(暗)明"`、`--p2` | 視街數而定 |
| `27td` | `--p1` 5 張、`--p2` 5 張、`--draws-left 0/1/2/3` | - |
| `27sd` | `--p1` 5 張、`--p2` 5 張、`--draws-left 0/1` | - |

通用選項：
- `--trials 10000`：Monte Carlo 次數（預設 10K）
- `--exact`：可窮舉時用窮舉（如 board 已 5 張）
- `--json`：JSON 輸出
- `--seed 42`：固定隨機種子（可重現）

---

## 🔬 計算原理

### Monte Carlo 模擬
1. 移除已知牌（玩家手牌 + board）
2. 隨機洗剩餘牌組
3. 補完 board / 對手暗牌 / 換牌結果
4. 評估每個玩家最終 hand
5. 統計勝/平/負次數

### 預設精度
- **10,000 trials**：誤差約 ±1-2%（互動使用足夠）
- **100,000 trials**：誤差約 ±0.3-0.5%（深度分析）
- **`--exact`**：board 已 5 張時用窮舉（精確值）

---

## ⚠ 已知限制

1. **不支援 hand range**（v1）：`AKs`、`QQ-TT` 等範圍輸入要等 v2
2. **2-7 Triple Draw 的對手抽牌策略是預設的**：用「保留 ≤ 7 的低牌」邏輯，不算 GTO
3. **不算 pot odds**：純 equity，不含下注決策建議
4. **效能**：Stud 7 人桌可能跑 3-5 秒（多人桌枚舉空間大）

---

## 📚 開發文件

- `PLAN.md` - 完整開發計畫（含 phase 規劃）
- `docs/card_format.md` - Card 字串格式規範
- `docs/api_for_ai.md` - JSON schema for Claude AI
- `docs/examples.md` - 各遊戲使用範例

---

## 🧪 測試

```bash
pytest                  # 跑所有測試
pytest tests/test_holdem.py -v
pytest --cov            # coverage 報告
```

### 已知答案測試
- AA vs KK preflop = 81.71%
- AKs vs QQ preflop = 46.0% / 54.0%
- 詳見 `tests/test_known_answers.py`

---

## 🆘 常見問題

### Q：為什麼選 Python？
A：撲克 library 最齊全（PokerKit、phevaluator）；適合 Python 學習與實踐。

### Q：為什麼不用網頁版？
A：v1 先 CLI（簡單可用）。Web UI（streamlit）等 v2。

### Q：Claude Code 怎麼用？
A：直接 Bash 呼叫 + `--json`，在 prompt 裡可直接解析結果。
詳見 `docs/api_for_ai.md`。

### Q：可以算 range vs range 嗎？
A：v1 不行。v2 規劃加。

### Q：跟 PokerStove / Equilab 差在哪？
A：那些只覆蓋 Hold'em / Omaha；本專案目標是**所有 9 款**。

---

## 🛠 給開發者

### 專案結構
見 `PLAN.md` 的 "專案架構" 章節。

### 貢獻
目前為個人專案，暫不收 PR。

### License
[MIT License](LICENSE)。可自由使用、修改、商用，需保留 copyright notice。

---

## 📞 聯絡

開發團隊 (AI 輔助)
本知識庫：`/path/to/project_root/`
