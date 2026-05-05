# Strategy Compare — 換牌策略比較工具

對 draw-style 撲克遊戲，當你拿到一手牌、面對某個對手 range，**「應該怎麼換最好？」**

`strategy-compare` 工具自動枚舉所有可能的 discard 組合（5-card hand: 32 種 / 4-card Badugi: 16 種），對每個策略跑 Monte Carlo 模擬，依 equity 排序輸出 ranking。

---

## 支援遊戲（10 款 draw-style）

| 遊戲 | `--game` 值 | hand 大小 | 策略數 |
|---|---|---|---|
| 5-card Draw High | `draw5h` | 5 | 32 |
| 2-7 Triple Draw | `27td` | 5 | 32 |
| 2-7 Single Draw | `27sd` | 5 | 32 |
| A-5 Triple Draw | `a5td` | 5 | 32 |
| A-5 Single Draw | `a5sd` | 5 | 32 |
| Archie | `archie` | 5 | 32 |
| Drawmaha (3 變體) | `drawmaha` | 5 | 32 |
| Badugi | `badugi` | 4 | 16 |
| Badacey | `badacey` | 5 | 32 |
| Badeucey | `badeucey` | 5 | 32 |

---

## 基本用法

```bash
poker-equity strategy-compare \
  --game <game-name> \
  --p1 <opponent-hand-or-range> \
  --p2 <your-hand> \
  --draws-left <N> \
  --target-player p2 \
  --trials 5000
```

**核心參數**：
- `--target-player`（預設 `p2`）：你想算哪個玩家的策略
- `--trials`（預設 5000）：每個策略跑的次數，越多越準
- 其他玩家依 `--policy heuristic` 預設策略換牌

---

## 範例 1：Drawmaha 27 中的策略比較

**情境**：你（P2）拿到 `5s5cQdQh + 1 張未知`，對手（P1）range 是 `1card-to-T`，board flop 是 `9d6h4s`。Hand-side 是 27 lowball。

```bash
poker-equity strategy-compare --game drawmaha \
  --p1 "1card-to-10" \
  --p2 "5s5cQdQhxx" \
  --board "9d6h4s" \
  --draws-left 1 \
  --hand-side 27 \
  --target-player p2 \
  --trials 5000
```

輸出（節錄前 3 名 + 倒數 2 名）：

| 名次 | 策略 | Discard | Equity | Scoop | Hand | Board | Split | Quart | Zero |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 🥇 | **Keep one 5** | [1,2,3,4] | **43.01%** | 16.92% | 18.72% | 28.88% | 47.60% | 3.58% | 31.90% |
| 🥈 | Drop all 5 | [0,1,2,3,4] | 39.44% | 13.60% | 18.68% | 30.68% | 49.36% | 1.76% | 35.28% |
| 🥉 | Drop both pairs | [0,1,2,3] | 39.37% | 14.32% | 16.80% | 31.28% | 48.08% | 1.46% | 36.14% |
| ... | ... | ... | ... | ... | ... | ... | ... | ... | ... |
| 🐢 | Drop unknown only | [4] | 21.55% | 1.00% | 1.36% | 38.94% | 40.30% | 1.46% | 57.24% |
| 🐢 | Pat (不換) | [] | 21.30% | 0.72% | 1.66% | 38.50% | 40.16% | 1.74% | 57.38% |

**洞察**：
- 「留一張 5、丟其他 4 張」最佳（43.01%）— 比「全換 5 張」高 ~3.6 pp
- 為什麼？5 是 27 lowball 中的 valid lo card，留 1 張 5 = 已固定 1 張低牌
- Pat 最差（21.30%）— 兩對在 27 lo 中是垃圾，不換等於放棄 hand side

---

## 範例 2：27 Triple Draw 強牌策略

**情境**：你拿 pat 7-low (`2h3d4c5s7h`)，對手 random，3 次抽牌剩 1 次。

```bash
poker-equity strategy-compare --game 27td \
  --p1 random \
  --p2 "2h3d4c5s7h" \
  --draws-left 1 \
  --target-player p2
```

預期結果：**Pat 應該是最佳**（你已成 7-low，換任何牌都會讓 hand 變弱）。

---

## 範例 3：Badugi 4-card 策略

**情境**：你拿 `As2h3d4c`（A234 rainbow Badugi nuts），對手 random，剩 1 抽。

```bash
poker-equity strategy-compare --game badugi \
  --p1 random \
  --p2 "As2h3d4c" \
  --draws-left 1 \
  --target-player p2
```

預期：**Pat 最佳**（已成 4-card Badugi nuts）。Badugi 用 4-card 策略集（16 種）。

---

## 輸出欄位解讀

### Winner-take-all 遊戲（draw5h / 27 / a5）
- **Win** / **Tie** / **Lose**

### Split-pot 遊戲（archie / badacey / badeucey）
- **Equity**：整體 equity（含 hi + lo 半）
- **Scoop**：通吃整池
- **Hi only** / **Lo only**：只贏一邊
- **Split**：pot 被分兩半（你拿其中一邊）= Hi only + Lo only
- **Quart**：被多人 tie 分某邊
- **Zero**：兩邊都沒贏

### Drawmaha
- 同上，但欄位名是 **Board** / **Hand**（不是 Hi / Lo）
- Board side = PLO 5-card hi 規則
- Hand side = 5-card draw hi / 27 lowball / Badugi（依 `--hand-side`）

---

## 遊戲特定參數

### Drawmaha
- `--board "9d6h4s"`：community board（0/3/4/5 張）
- `--hand-side hi|27|badugi`：hand 評估規則
- Range syntax 依 `--hand-side`：
  - `hi`: `pair+`、`trips+`、`AAxxx` 等
  - `27`: `pat-7`、`1card-to-7` 等
  - `badugi`: `pat-4`（=nuts）、`pat-7` 等

### Archie
- `--hi-qualifier 66|99`：66+ (亞洲常用) 或 99+
- `--no-qualifier-rule split|best-high`：雙無 qualify 時平分或最高 hi 拿池

---

## 進階：自訂策略（Python API）

如果預設 32 種策略太多/不夠用，可用 Python API 自訂：

```python
from poker_equity.core.strategy_compare import (
    custom_strategies,
    compare_strategies,
)
from poker_equity.games import drawmaha

strategies = custom_strategies([
    ("Pat", []),
    ("Drop QQ", [2, 3]),
    ("Drop both pairs", [0, 1, 2, 3]),
    ("Drop all", [0, 1, 2, 3, 4]),
])

def setup():
    return drawmaha.parse_drawmaha_input(
        p_hands={"p1": "1card-to-10", "p2": "5s5cQdQhxx"},
        board_str="9d6h4s",
        draws_left=1,
        hand_side="27",
        trials=5000,
        seed=42,
    )

results = compare_strategies(
    setup_fn=setup,
    calc_fn=drawmaha.calc_drawmaha_equity,
    strategies=strategies,
    target_player="p2",
)

for r in results:
    print(f"{r.label}: {r.target_equity*100:.2f}%")
```

---

## 注意事項

- **Trials 數**：5000 trials 誤差 ~±1.4%。若策略間 equity 差距 < 2%，建議 10000+ trials
- **Seed**：固定 `--seed 42` 可重現比較
- **Pot odds**：本工具只算 equity，**不算 pot odds**。若 equity < (call / pot) 應 fold
- **Heuristic 對手**：其他玩家用內建 heuristic 換牌策略；對 GTO 對手結果可能略不同
- **Stud 系列不適用**：Stud / Stud8 / Razz 沒有玩家主動換牌，不在工具範圍

---

## MCP 用法（透過 Claude Code）

如果裝了 MCP server（見 [docs/MCP.md](MCP.md)），直接問 Claude：

> 「Drawmaha 27 我拿 5s5cQdQh+xx，board 9d6h4s，對手 1card-to-T，我該怎麼換？」

Claude 自動呼叫 `strategy_compare` MCP tool 並回報排名。
