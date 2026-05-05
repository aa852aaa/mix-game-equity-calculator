# API for AI（Claude Code 等 LLM 調用指南）

> 這份是給 LLM agent（Claude Code、Cursor、自己的 Mix Game model）看的 API 規範
> 重點：用 `--json` flag + 標準化 schema，agent 可直接 Bash 呼叫並解析結果

---

## 🎯 核心原則

1. **CLI 介面 = AI 介面**：所有 9 款遊戲都用同一個 `poker-equity` 命令 + 子命令
2. **`--json` flag** 切換 output 為純 JSON（無 ANSI 色碼、無美化）
3. **Stable schema**：output 結構穩定，agent 可放心解析
4. **可重現**：傳 `--seed N` 確保結果可重現

---

## 📋 子命令清單

| 子命令 | 遊戲 | Input 必填 | Optional |
|---|---|---|---|
| `nlhe` | No-Limit Hold'em | `--p1, --p2` (2 張) | `--board, --p3..--p9, --trials, --seed, --exact` |
| `lhe`  | Limit Hold'em | 同上 | 同上 |
| `plo`  | Pot-Limit Omaha | `--p1, --p2` (4 張) | 同上 |
| `lo8`  | Limit Omaha Hi-Lo 8/B | `--p1, --p2` (4 張) | 同上（output 多 hi/lo split）|
| `stud` | 7-Card Stud High | `--p1, --p2` (帶括號區分明暗)| `--p3..--p7, --trials, --seed` |
| `stud8`| Stud Hi-Lo 8/B | 同 stud | 同上（output 多 hi/lo split）|
| `razz` | Razz | 同 stud | 同上 |
| `27td` | 2-7 Triple Draw | `--p1, --p2` (5 張), `--draws-left 0/1/2/3` | `--trials, --seed` |
| `27sd` | NL 2-7 Single Draw | `--p1, --p2` (5 張), `--draws-left 0/1` | 同上 |

---

## 📝 Output JSON Schema（**穩定版**）

### 通用結構

```typescript
interface EquityResult {
  game: string;              // 例 "nlhe", "plo", "stud8"
  trials: number;            // 實際跑的模擬次數
  exact: boolean;            // 是否用窮舉（true 時 trials 反映窮舉量）
  elapsed_seconds: number;   // 計算耗時
  seed: number | null;       // 隨機種子（null = 沒指定）
  results: PlayerResult[];   // 每個玩家的 equity
  warnings?: string[];       // 警告（非錯誤），如 "P3 hole cards unknown, randomized"
}

interface PlayerResult {
  player: string;            // "p1", "p2", ...
  hand: string;              // input 原始字串（"AsKs" 或 "(AsKs)Qc"）

  // 高牌唯一池（NLHE / LHE / PLO / Stud / 27td / 27sd）：
  win?: number;              // 0.0 - 1.0
  tie?: number;              // 0.0 - 1.0（與一個或多個對手平分）
  lose?: number;             // 0.0 - 1.0（補：win + tie + lose = 1）

  // 分池（LO8 / Stud8）：
  scoop?: number;            // 全拿
  hi_only?: number;          // 拿高半
  lo_only?: number;          // 拿低半
  quartered_hi?: number;     // 拿 1/4 高（與另一人平分高）
  quartered_lo?: number;     // 拿 1/4 低
  zero?: number;             // 一無所獲

  // Razz 是 lowball pure（用 win/tie/lose 即可）
}
```

---

## 🧪 範例：NLHE

### Input
```bash
poker-equity nlhe --p1 "AsKs" --p2 "QcQd" --board "JsTd2c" --trials 10000 --seed 42 --json
```

### Output
```json
{
  "game": "nlhe",
  "trials": 1980,
  "exact": true,
  "elapsed_seconds": 0.45,
  "seed": 42,
  "results": [
    {
      "player": "p1",
      "hand": "AsKs",
      "win": 0.4768,
      "tie": 0.0162,
      "lose": 0.5070
    },
    {
      "player": "p2",
      "hand": "QcQd",
      "win": 0.5070,
      "tie": 0.0162,
      "lose": 0.4768
    }
  ]
}
```

> 註：board 已 3 張時剩 47 cards 中選 turn + river = 47×46/2 = 1081 種 → exact 可行

---

## 🧪 範例：PLO

```bash
poker-equity plo --p1 "AsKsQsJs" --p2 "AcAdKcKd" --board "JhTh2c" --json
```

```json
{
  "game": "plo",
  "trials": 1081,
  "exact": true,
  "elapsed_seconds": 0.62,
  "seed": null,
  "results": [
    {"player": "p1", "hand": "AsKsQsJs", "win": 0.6201, "tie": 0.0124, "lose": 0.3675},
    {"player": "p2", "hand": "AcAdKcKd", "win": 0.3675, "tie": 0.0124, "lose": 0.6201}
  ]
}
```

---

## 🧪 範例：LO8（Hi-Lo Split）

```bash
poker-equity lo8 --p1 "As2s3c4c" --p2 "KsKdQsQd" --board "5h6d8c" --json
```

```json
{
  "game": "lo8",
  "trials": 10000,
  "exact": false,
  "elapsed_seconds": 1.21,
  "seed": null,
  "results": [
    {
      "player": "p1",
      "hand": "As2s3c4c",
      "scoop": 0.0421,
      "hi_only": 0.0512,
      "lo_only": 0.6234,
      "quartered_hi": 0.0089,
      "quartered_lo": 0.0834,
      "zero": 0.1910,
      "equity": 0.5612
    },
    {
      "player": "p2",
      "hand": "KsKdQsQd",
      "scoop": 0.1910,
      "hi_only": 0.6234,
      "lo_only": 0.0512,
      "quartered_hi": 0.0834,
      "quartered_lo": 0.0089,
      "zero": 0.0421,
      "equity": 0.4388
    }
  ]
}
```

> `equity` 欄位 = scoop + 0.5×(hi_only + lo_only) + 0.25×(quartered_hi + quartered_lo)
> 這是「拿到的池子的期望比例」

---

## 🧪 範例：Stud8

```bash
poker-equity stud8 --p1 "(2cAh)3d4d5s" --p2 "(KsQs)Js2sTc" --json
```

```json
{
  "game": "stud8",
  "trials": 10000,
  "elapsed_seconds": 2.45,
  "results": [
    {
      "player": "p1",
      "hole_cards": ["2c", "Ah"],
      "up_cards": ["3d", "4d", "5s"],
      "scoop": 0.3142,
      "hi_only": 0.0823,
      "lo_only": 0.4521,
      "quartered_hi": 0.0124,
      "quartered_lo": 0.0612,
      "zero": 0.0778,
      "equity": 0.6422
    },
    ...
  ]
}
```

---

## 🧪 範例：Razz

```bash
poker-equity razz --p1 "(AsKs)Qc" --p2 "(2c3c)4d" --json
```

```json
{
  "game": "razz",
  "trials": 10000,
  "elapsed_seconds": 1.12,
  "results": [
    {"player": "p1", "hole_cards": ["As", "Ks"], "up_cards": ["Qc"], "win": 0.21, "tie": 0.01, "lose": 0.78},
    {"player": "p2", "hole_cards": ["2c", "3c"], "up_cards": ["4d"], "win": 0.78, "tie": 0.01, "lose": 0.21}
  ]
}
```

---

## 🧪 範例：2-7 Triple Draw

```bash
poker-equity 27td --p1 "2c3d4s7h8c" --p2 "AsAhKcKdQc" --draws-left 3 --json
```

```json
{
  "game": "27td",
  "trials": 10000,
  "draws_left": 3,
  "elapsed_seconds": 1.85,
  "results": [
    {"player": "p1", "hand": "2c3d4s7h8c", "win": 0.62, "tie": 0.01, "lose": 0.37, "auto_draw_strategy": "default"},
    {"player": "p2", "hand": "AsAhKcKdQc", "win": 0.37, "tie": 0.01, "lose": 0.62, "auto_draw_strategy": "default"}
  ],
  "warnings": [
    "Auto-draw strategy applied: keep cards <= 7, fold pairs/Aces. For more accurate equity, both players need to specify draw choices manually (v2 feature)."
  ]
}
```

---

## ⚠ Error Output（JSON 模式）

```json
{
  "error": true,
  "code": "INVALID_CARD",
  "message": "玩家 P1 的手牌 'AsAs' 含重複牌（兩張黑桃 A）",
  "english": "Player P1 hand 'AsAs' contains duplicate card (two Ace of Spades)",
  "details": {
    "player": "p1",
    "input": "AsAs"
  }
}
```

### Error Code 列表
| Code | 中文 | English |
|---|---|---|
| `INVALID_CARD` | 牌字串無效 | Invalid card string |
| `DUPLICATE_CARD` | 重複牌 | Duplicate card |
| `WRONG_CARD_COUNT` | 張數不對 | Wrong number of cards |
| `UNKNOWN_GAME` | 未知遊戲 | Unknown game |
| `MISSING_PLAYER` | 至少要 2 玩家 | At least 2 players required |
| `BOARD_TOO_LONG` | board > 5 張 | Board too long |
| `INTERNAL_ERROR` | 內部錯誤 | Internal error |

---

## 🤖 Claude Code 使用範例

### Pattern 1：Bash + jq
```bash
result=$(poker-equity nlhe --p1 "AsKs" --p2 "QcQd" --json)
p1_win=$(echo "$result" | jq -r '.results[0].win')
echo "P1 win rate: $p1_win"
```

### Pattern 2：Python
```python
import subprocess, json
out = subprocess.run(
    ["poker-equity", "plo", "--p1", "AsKsQsJs", "--p2", "AcAdKcKd", "--json"],
    capture_output=True, text=True
)
data = json.loads(out.stdout)
print(f"P1 PLO equity: {data['results'][0]['win']:.1%}")
```

### Pattern 3：Claude Code prompt（直接讓 AI 用）
> 「請幫我算 NLHE preflop AsKs vs QcQd 的 equity」
>
> Claude Code → 跑 `poker-equity nlhe --p1 "AsKs" --p2 "QcQd" --json` → 解析回應

---

## 🆕 v0.1.1：未知牌支援

每張未知牌用 `??` 或 `xx`（兩字符對齊已知牌格式）。

| 寫法 | 意思 |
|---|---|
| `xx` | 1 張未知（推薦：避 shell wildcard）|
| `??` | 1 張未知（直觀但 PowerShell / bash 會展開）|
| `xxxx` | 2 張未知（Hold'em 對手）|
| `xxxxxxxx` | 4 張未知（PLO 對手）|
| `xxxxxxxxxx` | 5 張未知（Draw 對手）|
| `(xx)9d` | Stud 暗牌未知 + 明牌 9d |
| `Asxx` | 部分已知（1 張 As）+ 1 張未知 |

### Output 多了欄位
```json
{
  "results": [
    {"player": "p2", "hand": "xxxx", "unknown_cards": 2, "win": 0.318, ...}
  ]
}
```

### 範例
```bash
# AA vs random preflop（標準 ~85%）
poker-equity nlhe --p1 AsAd --p2 xxxx --json

# Stud：對手只露明牌
poker-equity stud --p1 "(AsAd)Kc" --p2 "(xx)9h" --json

# 2-7 TD：對手完全未知
poker-equity 27td --p1 2c3d4s5h7c --p2 xxxxxxxxxx --draws-left 3 --json
```

### 限制
- 未知牌會強制 Monte Carlo（即使 board 已 5 張）
- 「random」= 從所有可能 hand 均勻抽（不是真實 range）
- v0.2 規劃：hand range 支援（`AKs+`、`QQ-TT`）

---

## 🚧 v1 其他限制（**v2 才會加**）

- ❌ Hand range：`AKs+`、`QQ-TT` 不支援
- ❌ Weighted range：對手「50% AA + 30% KK」之類
- ❌ Equity by street：只算最終 equity，不分 flop/turn/river
- ❌ Pot odds：不算下注決策
- ❌ Big O / Courchevel 等 Dealer's Choice 額外項目
- ❌ MCP server 介面（v2 會包）

---

## 📌 版本

- **v0.1**：規劃中，schema 可能微調
- **v1.0**：9 款 + CLI + JSON
- **v2.0**：MCP server、hand range、equity by street

---

## 📞 schema 變更通知

未來 schema 變動會在 `log.md` 標 `## [date] api-change | <description>`。
建議 agent 在使用前讀 `--version` 確認版本。
