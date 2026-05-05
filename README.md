# Mix Game Equity Calculator

> **目標**：支援所有常見撲克變體，為 Mix Game 提供完整的 equity（勝率）計算工具
> **使用對象**：玩家 / Mix Game 教學 / Claude Code 等 AI agent
> **狀態**：✅ **v0.5 完成** — **22 款遊戲全部支援 hand range + per-player strategy compare**

---

## 🎯 支援的 22 款遊戲

依 game family 分組：

### Hold'em（2 款）
| # | 遊戲 | 簡稱（CLI / MCP）|
|---|---|---|
| 1 | No-Limit Hold'em | `nlhe` |
| 2 | Limit Hold'em | `lhe` |

### Omaha 4-card（2 款）
| # | 遊戲 | 簡稱 |
|---|---|---|
| 3 | Pot-Limit Omaha | `plo` |
| 4 | Limit Omaha Hi-Lo 8-or-Better | `lo8` |

### Omaha 5-card（4 款）
| # | 遊戲 | 簡稱 |
|---|---|---|
| 5 | 5-Card PLO（hi only）| `plo5` |
| 6 | Big O（5-Card PLO Hi-Lo 8/B split）| `bigo` |
| 7 | Courchevel（5-card + 1 預翻，hi only）| `courchevel` |
| 8 | Courchevel Hi-Lo 8/B | `courchevel8` |

### Stud（4 款）
| # | 遊戲 | 簡稱 |
|---|---|---|
| 9 | Seven Card Stud | `stud` |
| 10 | Seven Card Stud Hi-Lo 8/B | `stud8` |
| 11 | Seven Card Stud Hi-Lo No Qualifier（lo 用 Razz 規則）| `studhl` |
| 12 | Razz（Stud Lowball）| `razz` |

### Lowball Draw（4 款）
| # | 遊戲 | 簡稱 |
|---|---|---|
| 13 | 2-7 Triple Draw（Limit）| `27td` |
| 14 | 2-7 Single Draw（NL）| `27sd` |
| 15 | A-5 Triple Draw（California Lowball）| `a5td` |
| 16 | A-5 Single Draw | `a5sd` |

### Draw High（1 款）
| # | 遊戲 | 簡稱 |
|---|---|---|
| 17 | 5-card Draw High（傳統 5-card draw）| `draw5h` |

### Badugi 系列（3 款）
| # | 遊戲 | 簡稱 |
|---|---|---|
| 18 | Badugi（4 張）| `badugi` |
| 19 | Badacey（5 張：A-5 + Badugi split）| `badacey` |
| 20 | Badeucey（5 張：2-7 + Badugi split）| `badeucey` |

### Mixed split（2 款）
| # | 遊戲 | 簡稱 |
|---|---|---|
| 21 | Archie（5-card draw + A-5 split + 雙 qualifier）| `archie` |
| 22 | Drawmaha（5 hole + 5 board + draw + Board/Hand split，3 hand-side 變體）| `drawmaha` |

> **未來目標**：持續加入其他 mix game 變體（Crazy Pineapple / Pineapple / 其他罕見變體等）。
> 新增遊戲時會同步更新此清單。

---

## 🚀 安裝

```bash
git clone https://github.com/aa852aaa/mix-game-equity-calculator.git
cd mix-game-equity-calculator

# 建議建虛擬環境
python -m venv .venv
# Windows
.venv\Scripts\activate
# Mac/Linux
source .venv/bin/activate

# 安裝
pip install -r requirements.txt
pip install -e .

# 驗證
poker-equity --help
pytest                  # 555 tests，預期全綠
```

需要 Python 3.11+。

---

## 📖 三種使用介面

### 1. 人類 CLI（彩色表格）

```bash
poker-equity nlhe --p1 AsKs --p2 QcQd --board JsTd2c
poker-equity plo --p1 AAxx --p2 A2xx --board 9d8d7d
poker-equity drawmaha --p1 1card-to-10 --p2 5s5cQdQhxx \
  --board 9d6h4s --draws-left 1 --hand-side 27
```

### 2. JSON（給 AI / 程式呼叫）

```bash
poker-equity nlhe --p1 AsKs --p2 QcQd --board JsTd2c --json
```

回傳結構化 dict（含 `results` array、`trials`、`exact` 等）。完整 schema 見 [docs/api_for_ai.md](docs/api_for_ai.md)。

### 3. MCP Server（Claude Code 直接呼叫）

設定 `.mcp.json`：
```json
{
  "mcpServers": {
    "poker-equity": {
      "command": "python",
      "args": ["-m", "poker_equity.mcp_server"]
    }
  }
}
```

啟動 Claude Code 後，自然語言問題會自動呼叫對應的 11 個 MCP tools（涵蓋全 21 款 + strategy_compare）。詳見 [docs/MCP.md](docs/MCP.md)。

---

## 🃏 Card 字串格式

### 基本（Hold'em / Omaha / Draw / Badugi）
- `AsKs` = 黑桃 A + 黑桃 K（每張 2 字符：rank + suit）
- Rank: `2 3 4 5 6 7 8 9 T J Q K A`
- Suit: `s`(♠) `h`(♥) `d`(♦) `c`(♣)
- 未知牌: `xx` 或 `??`（Windows shell 推薦用 `xx`）
- 範例：`AsKsQsJsTs` = royal flush；`xxxxxx` = 3 張未知

### Stud（明暗牌）
- 簡寫：`(暗牌)明牌` 例：`(AsKs)Qc` 或 `(xx)Qc`（暗牌未知）
- 或分開：`--p1-down AsKs --p1-up Qc`

完整規範見 [docs/card_format.md](docs/card_format.md)。

---

## 🎯 Hand Range（21 款全支援）

每款遊戲都支援 range 輸入（語意正確、各家慣用語法）：

| Game family | Range 語法範例 |
|---|---|
| Hold'em | `AA` / `AKs` / `JJ+` / `AJs+` / `JTs-87s` / `random` |
| 4-card Omaha | `AAxx` / `A2xx` / `AAds`（雙花）/ `AAKKds` |
| 5-card Omaha | `AAxxx` / `A2xxx` / `AAAxx` / `AAKKx` |
| Stud（暗牌 sampler）| `(low)Qc` / `(big)Kc` / `(wheel)Ah` / `(pair)Qc` |
| 27 lowball | `pat-7` / `pat-8` / `1card-to-7` / `2card-to-8` |
| A-5 lowball | `pat-wheel`（=pat-5）/ `pat-7` / `1card-to-7` |
| 5-card draw high | `pair+` / `2pair+` / `trips+` / `flush+` / `AAxxx` |
| Badugi 系列 | `pat-N` (4..13) / `nuts` / `pat-wheel` |
| Drawmaha | 依 `--hand-side` 路由：`hi=pair+/AAxxx`、`27=pat-7`、`badugi=pat-4` |

完整 syntax 見 [docs/range_syntax.md](docs/range_syntax.md)。

範例：
```bash
# AA range vs random in NLHE
poker-equity nlhe --p1 "AA" --p2 random --board JsTd2c

# 5-card Omaha AAxxx vs random
poker-equity plo5 --p1 "AAxxx" --p2 random
```

---

## 🔧 Strategy Compare —「應該怎麼換最好？」

針對 draw-style 遊戲（10 款），自動枚舉所有可能的 discard 組合（5-card: 32 種 / Badugi: 16 種），依 equity 排序輸出**最佳換牌策略**。

```bash
poker-equity strategy-compare --game drawmaha \
  --p1 "1card-to-10" --p2 "5s5cQdQhxx" \
  --board "9d6h4s" --draws-left 1 --hand-side 27 \
  --target-player p2 --trials 5000
```

回傳 32 種策略 ranking + 最佳策略推薦。

完整說明、範例、輸出欄位解讀見 [docs/strategy_compare.md](docs/strategy_compare.md)。

---

## 💀 Dead Cards（Stud 系列）

Stud / Stud8 / Razz 支援已知燒掉/不在 deck 的牌（如其他 fold 玩家明牌、dealer burn）。

```bash
poker-equity razz --p1 "(As2h)3d" --p2 "(KsKh)Qd" \
  --dead-cards "4s5s6s4d5d"
# 5 張低牌已知 dead → P1 完成 Razz 機率下降
```

---

## ⚙️ 通用選項（所有子命令）

- `--trials 10000`：Monte Carlo 次數（預設 10K）
- `--exact`：可窮舉時用窮舉（如 board 已 5 張）
- `--json`：JSON 輸出（給 AI / 程式用）
- `--seed 42`：固定隨機種子（可重現）

---

## 🔬 計算原理

### Monte Carlo 模擬
1. 移除已知牌（玩家手牌 + board + dead cards）
2. 隨機洗剩餘牌組
3. 補完 board / 對手暗牌 / 換牌結果（依 game 規則）
4. 評估每個玩家最終 hand
5. 統計勝/平/負次數（或 split pot 中的 scoop / hi-only / lo-only / quartered 等）

### 預設精度
- **10,000 trials**：誤差約 ±1-2%（互動使用足夠）
- **100,000 trials**：誤差約 ±0.3-0.5%（深度分析）
- **`--exact`**：board 已 5 張或 enumeration 空間小時用窮舉（精確值）

### Evaluator
- 主要用 [PokerKit](https://github.com/uoftcprg/pokerkit) 的 hand classes
- 5/6/7-card high 評估走 PokerKit 內建 lookup
- Lowball / Badugi 同樣走 PokerKit 對應 hand class

---

## 📚 文件導覽

| 檔案 | 內容 |
|---|---|
| [docs/card_format.md](docs/card_format.md) | Card 字串格式完整規範 |
| [docs/range_syntax.md](docs/range_syntax.md) | 21 款遊戲的 range 語法詳解 |
| [docs/strategy_compare.md](docs/strategy_compare.md) | 換牌策略比較工具 |
| [docs/MCP.md](docs/MCP.md) | MCP server setup + Claude Code 整合 |
| [docs/api_for_ai.md](docs/api_for_ai.md) | JSON schema for AI agent |
| [docs/examples.md](docs/examples.md) | 各遊戲使用範例集 |
| [PLAN.md](PLAN.md) | 開發計畫 / 架構紀錄 |

---

## 🧪 測試

```bash
pytest                          # 跑所有 555 tests
pytest tests/test_known_answers.py -v
pytest tests/test_drawmaha.py
pytest --cov                    # coverage
```

### 已知答案測試
- AA vs KK preflop ≈ 81.7%
- AKs vs QQ preflop ≈ 46% / 54%
- 詳見 [tests/test_known_answers.py](tests/test_known_answers.py)

---

## 🆘 常見問題

### Q：Range vs range 算嗎？
A：可以，21 款全支援 range syntax。見 [docs/range_syntax.md](docs/range_syntax.md)。

### Q：怎麼決定該換哪幾張？
A：用 `strategy-compare` 子命令，自動枚舉策略並排序。見 [docs/strategy_compare.md](docs/strategy_compare.md)。

### Q：Claude Code 怎麼用？
A：設定 MCP server 後直接用自然語言問。見 [docs/MCP.md](docs/MCP.md)。

### Q：跟 PokerStove / Equilab 差在哪？
A：PokerStove 等只覆蓋 Hold'em / Omaha；本工具目標是**所有 mix game 變體（21 款）+ MCP / strategy compare 等 AI 友善介面**。

### Q：對手抽牌策略是什麼？
A：預設 `heuristic`（教科書策略）。也提供 `basic`（永遠 pat）/ `pair-or-better` 等。對 GTO 對手 equity 可能略不同。

---

## 🛠 開發

### 專案結構
```
poker_equity/
├── core/           # card.py, range modules, output, strategy_compare
├── games/          # 各 game module（共 11 個 game module，含 21 款）
├── cli.py          # CLI 入口
├── mcp_server.py   # MCP server (FastMCP, 11 tools)
└── exceptions.py
tests/              # 555 tests
docs/               # 完整文件
scripts/            # 一次性分析腳本範例
```

### 貢獻
歡迎 PR / Issue。請先跑 `pytest` 確認 555 測試全綠再提交。

### License
[MIT License](LICENSE)。可自由使用、修改、商用，需保留 copyright notice。

---

## 📞 開發

開源工具 / AI 輔助開發
