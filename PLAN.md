# Mix Game Equity Calculator - 開發計畫 v0.2

> v0.2 變更（2026-04-25）：整合 Gemini + Codex 雙諮詢
> - **Phase 1 不引入 phevaluator**（先用 PokerKit correctness-first）
> - **Stud 系列加 `--p1-down` / `--p1-up` 明確旗標**（簡寫格式仍支援）
> - **2-7 TD 用 `DrawPolicy` 可插拔**（不硬寫死）
> - **新增測試類別**（known answers、seed reproducibility、dead cards、low qualifier）
> - 諮詢紀錄：`_meta/experiments/2026-04-25-equity-calc-arch-consultation.md`

---

> 為 WSOP Poker Players Championship（PPC）9 款遊戲打造 equity 計算器
> 雙介面：人類 CLI + AI（Claude Code）可調用
> 撰寫者：Claude（Wei 為使用者，Python 學齡 < 6 個月）

---

## 🎯 專案目標

### 9 款遊戲（PPC 2021 起的格式）

| # | 遊戲 | Hand Eval 類型 | 結構 |
|---|---|---|---|
| 1 | **Limit Hold'em**（LHE）| 5-from-7 high | Community（2 hole + 5 board）|
| 2 | **No-Limit Hold'em**（NLHE）| 5-from-7 high | 同上 |
| 3 | **Pot-Limit Omaha**（PLO）| 5-from-(2-of-4 hole + 3-of-5 board) high | Community |
| 4 | **Limit Omaha Hi-Lo 8/B**（LO8）| Same Hi + 8-or-Better Low | Split pot |
| 5 | **Razz**（A-5 Stud Lowball）| 5-from-7 A-5 lowball | Stud（明暗牌）|
| 6 | **Seven Card Stud** | 5-from-7 high | Stud |
| 7 | **Seven Card Stud Hi-Lo 8/B**（Stud8）| Same Hi + 8-or-Better Low | Stud + Split |
| 8 | **Limit 2-7 Triple Draw Lowball** | 5-card 2-7 lowball | Draw（三次換牌）|
| 9 | **No-Limit 2-7 Single Draw Lowball** | 5-card 2-7 lowball | Draw（一次換牌）|

### 兩種輸出介面

#### A) 人類 CLI 模式
```bash
poker-equity nlhe --p1 "AsKs" --p2 "QcQd" --board "Js Td 2c"
# 輸出（人類友善表格）：
# ┌────────┬─────────┬──────┬──────┐
# │ Player │ Hand    │ Win% │ Tie% │
# ├────────┼─────────┼──────┼──────┤
# │ P1     │ AsKs    │ 47.5 │  1.2 │
# │ P2     │ QcQd    │ 51.3 │  1.2 │
# └────────┴─────────┴──────┴──────┘
# 模擬次數：10,000  耗時：0.8s
```

#### B) AI / JSON 模式
```bash
poker-equity nlhe --p1 "AsKs" --p2 "QcQd" --board "JsTd2c" --json
# 輸出純 JSON：
{
  "game": "nlhe",
  "trials": 10000,
  "elapsed_seconds": 0.8,
  "results": [
    {"player": "p1", "hand": "AsKs", "win": 0.475, "tie": 0.012, "lose": 0.513},
    {"player": "p2", "hand": "QcQd", "win": 0.513, "tie": 0.012, "lose": 0.475}
  ]
}
```

> **設計原則（Gemini 建議）**：
> CLI + `--json` flag 比 MCP server 簡單得多，且 Claude Code 可直接 Bash 呼叫並解析 JSON。
> 等 v1.0 穩定後，再考慮包成 MCP server。

---

## 🛠 技術選型（Gemini + Codex 共識）

### v0.1 / Phase 1 主要 Library（**最小依賴**）

| 套件 | 用途 | 為什麼選它 |
|---|---|---|
| **PokerKit** | 規則引擎 + hand evaluation（**全部用它**）| Codex 建議 correctness-first，先別引 phevaluator |
| **click** | CLI 介面框架 | Pythonic、多旗標好寫 |
| **rich** | 終端表格美化 | 人類輸出時的 pretty-print |

### v1.0+ 才加（hot path 優化）

| 套件 | 用途 | 何時加 |
|---|---|---|
| **phevaluator** | 5/6/7 張 C 級高速評估 | 等 9 款都跑通、profile 找熱點 |

### 為什麼這樣選
- **Codex 警告**：太多 library 會增加 v0.1 學習曲線
- **Gemini 同意**：PokerKit 已涵蓋 9 款的 hand evaluator
- **eval7 / treys**：只專精 Hold'em，9 款不夠用 → 排除
- **MCP server**：對 Python 新手太重，**v1 先 CLI**

### Python 版本
- **Python 3.11+**（PokerKit 需要）

---

## 🏗 專案架構

```
equity_calculator/
├── PLAN.md                    ← 本檔
├── README.md                  ← 安裝 + 使用說明（Wei 看的）
├── requirements.txt           ← pip dependencies
├── pyproject.toml             ← 套件設定（讓 pip install -e . 可用）
│
├── poker_equity/              ← 主程式包
│   ├── __init__.py
│   ├── cli.py                 ← CLI 入口（click）
│   ├── core/
│   │   ├── __init__.py
│   │   ├── card.py            ← Card 解析（"AsKs" → [As, Ks]）
│   │   ├── deck.py            ← 牌組管理（remove dealt cards）
│   │   ├── monte_carlo.py     ← MC 模擬框架（共用）
│   │   └── output.py          ← 人類表格 vs JSON 雙模式
│   ├── games/
│   │   ├── __init__.py
│   │   ├── base.py            ← Game 抽象基類
│   │   ├── holdem.py          ← NLHE + LHE（共用 evaluator）
│   │   ├── omaha.py           ← PLO + LO8
│   │   ├── stud.py            ← Stud + Stud8 + Razz
│   │   └── draw_27.py         ← 2-7 TD + 2-7 SD
│   └── exceptions.py          ← 自訂錯誤類別
│
├── tests/                     ← pytest 測試
│   ├── __init__.py
│   ├── test_card.py
│   ├── test_holdem.py
│   ├── test_omaha.py
│   ├── test_stud.py
│   └── test_draw_27.py
│
├── docs/
│   ├── card_format.md         ← Card 字串格式規範（"AsKs", "AcKcTc")
│   ├── api_for_ai.md          ← 給 Claude AI 的 JSON schema 文件
│   └── examples.md            ← 各遊戲使用範例
│
└── benchmarks/                ← 效能測試
    └── speed_test.py          ← MC 10K vs 100K 比較
```

---

## 📝 Card 格式規範

### 標準寫法（rank + suit，無空格）
- **Rank**：`2 3 4 5 6 7 8 9 T J Q K A`
- **Suit**：`s`（黑桃）、`h`（紅心）、`d`（方塊）、`c`（梅花）
- **單張**：`As`、`Tc`、`2h`
- **多張串接**：`AsKs`、`AcKcTcJcQc`
- **板牌（Hold'em / Omaha）**：3-5 張連寫，如 `JsTd2c` 或 `JsTd2c8h7d`

### Stud / Razz 額外格式（區分明暗）
- **暗牌寫法**：`(AsKs)`（括號內為 hole cards / 暗牌）
- **明牌**：括號外直接寫，如 `(AsKs)Qc7d4h`
- **完整 7 張**：`(AsKs)QcJh4d2sX`（X = 未發或對手未亮）

### JSON 模式（更明確）
```json
{
  "hole_cards": ["As", "Ks"],
  "up_cards": ["Qc", "Jh", "4d"]
}
```

---

## 🎮 各遊戲 API 設計

### 1. NLHE / LHE
```bash
poker-equity nlhe --p1 "AsKs" --p2 "QcQd" --board "JsTd2c" [--trials 10000]
poker-equity lhe  --p1 "AsKs" --p2 "QcQd" --board ""        [--trials 10000]
```
- `--board` 可省略（preflop）或 3/4/5 張
- 支援多玩家：`--p1 ... --p2 ... --p3 ...`（最多 9 人）

### 2. PLO / LO8
```bash
poker-equity plo --p1 "AsKsQsJs" --p2 "AcAdKcKd" --board "JhTh2c"
poker-equity lo8 --p1 "As2s3s4s" --p2 "AcKcQcJc" --board "5h6h7c"
# LO8 結果包含 hi 與 lo 各自 equity
```

### 3. Stud / Stud8 / Razz（**雙 input 格式**）

#### 簡寫格式（懂的人快用）
```bash
poker-equity stud --p1 "(AsKs)Qc" --p2 "(7c8c)9d" --p3 "(2h3h)4s"
poker-equity stud8 --p1 "(AsKs)Qc" --p2 "(2c3c)4d"
poker-equity razz --p1 "(AsKs)Qc" --p2 "(2c3c)4d"
```

#### 明確旗標（**Codex 建議的預設、新手友善**）
```bash
poker-equity stud --p1-down "AsKs" --p1-up "Qc" --p2-down "7c8c" --p2-up "9d"
poker-equity razz --p1-down "AsKs" --p1-up "Qc" --p2-down "2c3c" --p2-up "4d"
```

> 兩種寫法**內部一律轉成 dataclass**：
> ```python
> @dataclass
> class StudHand:
>     down: list[Card]
>     up: list[Card]
> ```

### 4. 2-7 TD / NL 2-7 SD（**Draw Policy 可插拔，Codex 建議**）

```bash
# 預設 policy: 'heuristic'（保留 ≤7 的低牌、棄 pair/A）
poker-equity 27td --p1 "2c3d4s7h8c" --p2 "AsAcAdAhKc" --draws-left 3

# 指定 policy
poker-equity 27td --p1 "..." --p2 "..." --draws-left 3 --policy basic
poker-equity 27td --p1 "..." --p2 "..." --draws-left 3 --policy pat-or-draw1
poker-equity 27td --p1 "..." --p2 "..." --draws-left 3 --policy heuristic

# 自訂 policy（v1.5 才支援）
# poker-equity 27td --policy custom:my_module.MyPolicy
```

#### 內建 Policies
| Policy | 行為 |
|---|---|
| `basic` | 永遠 stand pat（最保守，equity 偏低）|
| `pat-or-draw1` | 已成 8-low 以上 pat，否則抽 1 |
| `heuristic`（**預設**）| 保留 ≤ 7 的低牌、棄 pair/A、棄 ≥ 8 |

#### 結構
```python
class DrawPolicy(Protocol):
    def decide(self, hand: list[Card], street: int, opponents_drew: list[int]) -> list[int]:
        """Return indices of cards to discard. Empty list = stand pat."""
        ...
```

> Output JSON 一定標明用了哪個 policy（可重現性）

---

## 🔬 Monte Carlo 模擬框架

### 共用流程
```python
def monte_carlo_equity(game, hands, board, trials=10000):
    wins = [0] * len(hands)
    ties = [0] * len(hands)

    deck = build_deck()
    deck.remove(all_known_cards)

    for _ in range(trials):
        deck.shuffle()
        # 補全未發的 board / 對手暗牌 / 換牌結果
        completed_hands, final_board = complete(hands, board, deck)
        # 評估
        winner_indices = evaluate(game, completed_hands, final_board)
        if len(winner_indices) == 1:
            wins[winner_indices[0]] += 1
        else:
            for i in winner_indices:
                ties[i] += 1
    return [
        {"win": w/trials, "tie": t/trials, "lose": (trials-w-t)/trials}
        for w, t in zip(wins, ties)
    ]
```

### Trials 預設
- **預設 10,000**（速度與準確性折衷，誤差約 1-2%）
- **`--trials 100000`**（深度分析）
- **`--exact`**（preflop 對 preflop 用窮舉，board 已 5 張時也用窮舉）

### Draw 遊戲特殊處理
2-7 TD 的「換牌策略」：
```python
def auto_pat_or_draw(hand, draws_left):
    """電腦對手的合理抽牌策略"""
    # 如果是 7-low 以下 made hand → pat
    # 否則保留 ≤ 7 的低牌、棄掉高牌
    ...
```

---

## 🧪 測試策略

### 單元測試（pytest）
- **Card 解析**：「AsKs」→ `[As, Ks]`、空字串、亂碼
- **Deck**：移除已發牌、重複偵測
- **各遊戲 evaluator**：
  - NLHE：經典 AA vs KK preflop ≈ 81.71% / 18.29%
  - PLO：AsAdKsKd ds vs random
  - Razz：A23 vs K22 等

### 已知答案測試（Known Answer Tests）
從教科書 / Wikipedia 抓 standard equity，例如：
- AA vs KK preflop = 81.71%
- AKs vs QQ preflop = 46.0% / 54.0%
- AsAd vs KsKd vs QsQd 三人 preflop = 67% / 22% / 11%

---

## 📦 安裝與使用（給 Wei 的版本）

### 安裝
```bash
cd "D:/Mix Game Master/equity_calculator"
pip install -r requirements.txt
pip install -e .  # 安裝為 editable，方便邊改邊用
```

### 第一次執行
```bash
poker-equity nlhe --p1 "AsKs" --p2 "QcQd"
```

---

## 🚧 開發階段（漸進式，**不要一次做完**）

### Phase 1：地基 ✅ 完成
- [x] 專案骨架（pyproject.toml、目錄結構）
- [x] Card / Deck 基礎類別（含 StudHand）
- [x] NLHE end-to-end 跑通（CLI + JSON）
- [x] LHE（共用 NLHE 邏輯）
- [x] 已知答案測試通過：AA vs KK ~82%（誤差 1% 在 100K trials 預期內）
- [x] 27 測試全 pass

### Phase 2：Omaha ✅ 完成
- [x] PLO（必用 2+3 法則）
- [x] LO8（PLO + 8-or-Better split + quartering）
- [x] 修了一個 bug：lowball winner 找法用 max() 不是 min()

### Phase 3：Stud 系列 ✅ 完成
- [x] 7-Card Stud（high）
- [x] Razz（A-5 lowball）
- [x] Stud Hi-Lo 8/B
- [x] 明暗牌雙 input：簡寫 `(AsKs)Qc` + 明確 `--p1-down/--p1-up`

### Phase 4：Draw 系列 ✅ 完成
- [x] Limit 2-7 Triple Draw（含 DrawPolicy 框架）
- [x] NL 2-7 Single Draw（共用實作）
- [x] 3 個內建 policies：basic / pat-or-draw1 / heuristic

### Phase 5：包裝與 polish（v0.1 已完成大半）
- [x] CLI help 中文化
- [x] README + examples.md + card_format.md + api_for_ai.md
- [ ] 效能 benchmark（待）
- [x] 給 AI 的 JSON schema 文件

### Phase 6（**選用**）：MCP 包裝（v2.0 規劃）
- [ ] 把 CLI 包成 MCP server
- [ ] Claude Code 可直接調用（目前用 Bash + jq 也已能用）

---

## ❓ 待 Wei 確認

### Q1：Python 環境
- Wei 你目前 Python 怎麼裝的？Anaconda / 純 python.org / pyenv？
- 用哪個 IDE？VS Code 嗎？

### Q2：是否要 venv
- 建議建一個專用 venv：`python -m venv .venv`
- 或用 conda env？

### Q3：MCP 是否現在就要做
- v1 先做 CLI（簡單）
- MCP 等 CLI 穩定後再包

### Q4：要不要 GUI？
- 你提到「不在意 UI」 → v1 純 CLI
- 後期可加 web UI（streamlit / gradio）

### Q5：開發節奏
- **A）我（Claude）一氣呵成全部做完**（可能 1 個對話結束完成 Phase 1-3）
- **B）一階段一個 PR / commit，每段給你看過再往下**
- 建議：**A**（Auto Mode 下，但每階段 commit）

---

## 📌 後續可能擴充

- 範圍 vs 範圍 equity（hand range parsing：`AA-QQ, AKs+`）
- Equity by street（flop / turn / river 各自 equity）
- Pot odds / required equity 計算
- 加入 Big O、Courchevel 等 Dealer's Choice 項目
- Web UI（streamlit）
- Discord bot / Telegram bot

---

## 📚 參考資料

- PokerKit 文件：<https://pokerkit.readthedocs.io/>
- PokerKit GitHub：<https://github.com/uoftcprg/pokerkit>
- PokerKit paper：<https://arxiv.org/pdf/2308.07327>
- phevaluator PyPI：<https://pypi.org/project/phevaluator/>
- HenryRLee PHE GitHub：<https://github.com/HenryRLee/PokerHandEvaluator>
- Gemini 諮詢紀錄：見 `_meta/experiments/2026-04-25-gemini-arch-advice.md`（待存）

---

**版本**：v0.1
**狀態**：等 Wei 確認 + Codex review
**下一步**：Codex review 後進 Phase 1
