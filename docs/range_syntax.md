# Hand Range 語法總表

> 所有 9 款支援 range（Stud/Razz/Stud8 v0.2.3 規劃中）
> 每款的語法略不同，因為不同遊戲的「range 概念」本來就不同

---

## 🃏 Hold'em（NLHE / LHE）— v0.2.0 完成

PokerStove 標準語法。

| 寫法 | 意思 | combo |
|---|---|---|
| `AA` / `KK` / ... | 任一對 | 6 |
| `AKs` / `JTs` / ... | 同花 | 4 |
| `AKo` / `JTo` / ... | 不同花 | 12 |
| `AK` (no suit) | s + o | 16 |
| `AsKs` | 具體 | 1 |
| `JJ+` | pair 從 X 起 (JJ, QQ, KK, AA) | 24 |
| `AJs+` | 同花從 X 起 (AJs, AQs, AKs) | 12 |
| `K8s+` | 同 K kicker (K8s, K9s, KTs, KJs, KQs) | 20 |
| `JJ-99` | pair 範圍 | 18 |
| `JTs-87s` | 同 gap connector | 16 |
| `KQs-K9s` | 同 high kicker | 16 |
| `AA, KK, AKs` | 多 range 串 | 16 |
| `random` / `any` | 全部 | 1326 |
| `xxxx` | 完全未知（同 random）| 1326 |

### 範例
```bash
poker-equity nlhe --p1 AsAd --p2 "QQ+, AKs, AKo"
poker-equity nlhe --p1 "JJ+" --p2 "AKs, AKo, QQ+"
```

---

## 🃏 Omaha（PLO / LO8）— v0.2.1 完成

PLO 沒 PokerStove 標準語法，這裡用「條件式 range」。

| 寫法 | 意思 | 例 |
|---|---|---|
| `AAxx` | 含某對（A）+ 任意 2 張 | AA**, AAJ7, AAQ2 等 |
| `KKxx` / `QQxx` / ... | 含某對 | |
| `AKxx` | 含 A 與 K（任意花色）| AK** |
| `A2xx` (LO8 用) | 含 A 與 2 | LO8 nut low draw |
| `AAKK` | 雙 pair（任意花色）| AA + KK |
| `AAds` | AA 雙同花 + 對應同花 X | premium |
| `AAKKds` | AA + KK 雙同花配對 | PLO 怪獸 |
| `AsAhKsKh` | 具體 4 張 | 1 個 |
| `random` / `any` | 任意 4 張 | - |
| `xxxxxxxx` | 完全未知（同 random）| - |

### 範例
```bash
poker-equity plo --p1 AsAhKsKh --p2 random
poker-equity plo --p1 AAds --p2 A2xx
poker-equity lo8 --p1 AsAh2s3h --p2 A2xx
```

---

## 🎴 2-7 Lowball Draw（27td / 27sd）— v0.2.2 完成

Draw 的 range 用「made-hand category」。

| 寫法 | 意思 | 例 |
|---|---|---|
| `pat-7` | 已成 7-low（5 張 unpaired ≤7、最高=7、無順無同花）| 7-5-4-3-2、7-6-5-3-2 等 4 種 rank |
| `pat-8` | 已成 8-low（最高=8）| 14 種 rank |
| `pat-9` | 已成 9-low（最高=9）| 34 種 rank |
| `1card-to-7` | 4 張 unpaired ≤7（無順）+ 1 張 high | - |
| `1card-to-8` | 4 張 unpaired ≤8 + 1 張 high | - |
| `2card-to-7` | 3 張 unpaired ≤7 + 2 張 high | - |
| `2card-to-8` | 3 張 unpaired ≤8 + 2 張 high | - |
| `random` / `any` | 任意 5 張 | - |
| `xxxxxxxxxx` | 完全未知（同 random）| - |
| `2c3d4s5h7c` | 具體 5 張 | 1 個 |

### 範例
```bash
poker-equity 27td --p1 pat-7 --p2 pat-8 --draws-left 0
poker-equity 27td --p1 2c3d4s5h7c --p2 pat-9 --draws-left 3
poker-equity 27td --p1 1card-to-7 --p2 pat-9 --draws-left 3
```

> 💡 **關於 A**：2-7 Lowball 中 A 是 **high**（不是 low）。所以 pat-N 的 N 不可能是 A（A 在 2-7 是垃圾）。

---

## 🃏 Stud / Razz / Stud8 — v0.2.3 完成 ✅

Stud 系列 range 用「暗牌 keyword」描述（third street 的暗 2 張）。

| 寫法 | 意思 | 適用 |
|---|---|---|
| `(low)X` | 暗 2 張都 ≤8 unpaired（A 為低）| Razz / Stud8 起手 |
| `(wheel)X` | 暗 2 張都 wheel cards (A,2,3,4,5) | Razz nut draw |
| `(big)X` | 暗 2 張都 ≥ J unpaired | Stud high pair starting |
| `(pair)X` | 暗 1 張與明牌 X 成 split pair | Stud / Razz |
| `(any)X` / `(random)X` | 任何（同 `(xx)X`，給 unknown 處理）| - |
| `(AsKs)Qc` | 具體暗牌 + 明牌 | - |
| `(xx)Qc` | 暗牌完全未知 | - |

### 範例
```bash
poker-equity razz --p1 "(2c3d)Ah" --p2 "(low)Qc"
poker-equity razz --p1 "(wheel)4h" --p2 "(xx)Qc"
poker-equity stud --p1 "(pair)Kc" --p2 "(big)9d"
poker-equity stud8 --p1 "(low)Ac" --p2 "(xx)9h"
```

實測結果：
- A23 specific vs (low) range = 74.20% / 25.80%（A23 領先 random low）
- (wheel) vs (xx) = 74.25% / 25.75%
- (pair)Kc vs (big)9d = 73.30% / 26.70%（split pair K 領先 big draw）
- (low)Ac vs (xx)9h Stud8 = 62.58% / 37.42%

### 限制
- 「(xx)X」與 keyword 互斥（前者是 unknown count，後者是 sampler）
- 只支援 third street 的 2 張暗牌（fourth street 以後的中街 range 未支援）
- 「pair」需要明牌（沒明牌時 sampler 回傳 None）
