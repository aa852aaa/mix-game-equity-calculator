# Card 字串格式規範

> Equity Calculator 接受的 Card 與 Hand 字串格式
> 相同格式同時用於：CLI 旗標 與 JSON input

---

## 1. 單張牌（Card）

### 格式
**`<rank><suit>`**（兩個字符，不分大小寫）

### Rank（13 種）
| 字符 | 意義 |
|---|---|
| `2` ~ `9` | 2 點 ~ 9 點 |
| `T` | 10 點（**用 T 不用 10**）|
| `J` | Jack |
| `Q` | Queen |
| `K` | King |
| `A` | Ace |

### Suit（4 種）
| 字符 | 中文 | Unicode |
|---|---|---|
| `s` | 黑桃 | ♠ |
| `h` | 紅心 | ♥ |
| `d` | 方塊 | ♦ |
| `c` | 梅花 | ♣ |

### 範例
- `As` = 黑桃 A
- `Tc` = 梅花 10
- `2h` = 紅心 2
- `Kd` = 方塊 K

---

## 2. 多張牌連寫（Hand）

### 規則
**直接連寫，無空格、無分隔符**

### 範例
- `AsKs` = 黑桃 A + 黑桃 K
- `AcKcQcJcTc` = 梅花皇家同花順 5 張
- `AsAdKsKd` = AA + KK 雙對（PLO 4 張手牌）

### 限制
- Hold'em：**2 張**
- Omaha 系列：**4 張**（PLO、PLO8、LO8）
- Big O / Courchevel：**5 張**（v2 才支援）
- Stud 系列：**最多 7 張**
- Draw 系列：**5 張**

---

## 3. Stud 系列特殊：明暗牌標記

### 暗牌（hole cards）
**用括號 `()` 包起來**

### 明牌（up cards / door cards）
**括號外直接接寫**

### 範例
- `(AsKs)Qc` = 暗牌 AsKs + 明牌 Qc（third street，3 張）
- `(AsKs)QcJh` = 多一張明牌（fourth street）
- `(AsKs)QcJh4d2c` = 五張中 2 暗 3 明（fifth/sixth street 之間）
- `(AsKs)QcJh4d2cX` = 第七街預留（X = 還沒發 / 對手暗牌未知）

### 為什麼要分？
Stud 的明牌是公開資訊，會影響：
- 其他玩家看得到 → 影響 dead card 計算
- equity 計算時，對手的 up cards 也是已知

### JSON 模式更精確
```json
{
  "p1": {
    "hole_cards": ["As", "Ks"],
    "up_cards": ["Qc"]
  }
}
```

---

## 4. Board（社群牌）

僅 **Hold'em / Omaha 系列** 用。

### 格式
連寫，無分隔，3-5 張：

| 街 | 張數 | 範例 |
|---|---|---|
| Preflop | 0 | `""` 或省略 `--board` |
| Flop | 3 | `JsTd2c` |
| Turn | 4 | `JsTd2c8h` |
| River | 5 | `JsTd2c8h7d` |

### CLI 範例
```bash
poker-equity nlhe --p1 "AsKs" --p2 "QcQd" --board "JsTd2c"
poker-equity plo --p1 "AsKsQsJs" --p2 "AcAdKcKd" --board "JhTh2c"
```

---

## 5. Draw 系列：當前手牌 + 剩餘抽牌數

### Format
- 玩家手牌：5 張連寫
- `--draws-left N`：剩下幾次抽牌

### 範例
```bash
# 2-7 Triple Draw - 已抽過一次（剩 2 次）
poker-equity 27td --p1 "2c3d4s7h8c" --p2 "AsAcAdAhKc" --draws-left 2

# NL 2-7 Single Draw - 還沒抽（剩 1 次）
poker-equity 27sd --p1 "2c3d4s7hKh" --p2 "5c6c7d8d9h" --draws-left 1

# 已抽完所有牌（直接攤牌）
poker-equity 27td --p1 "2c3d4s5h7c" --p2 "8c9dTsJh Kh" --draws-left 0
```

---

## 6. 完整 CLI 範例集

### Hold'em 系列
```bash
# Preflop AA vs KK
poker-equity nlhe --p1 "AsAd" --p2 "KsKd"

# Flop AKs vs QQ on broadway flop
poker-equity nlhe --p1 "AsKs" --p2 "QcQd" --board "JsTs2c"

# 3-way preflop
poker-equity nlhe --p1 "AsAd" --p2 "KsKd" --p3 "QcQd"
```

### Omaha 系列
```bash
# Preflop premium PLO
poker-equity plo --p1 "AsKsQsJs" --p2 "AcAdKcKd"

# PLO Hi-Lo with low draw vs high
poker-equity lo8 --p1 "As2s3c4c" --p2 "KsKdQsQd" --board "5h6d8c"
```

### Stud 系列
```bash
# Razz - third street（每人 3 張：2 暗 + 1 明）
poker-equity razz --p1 "(AsKs)Qc" --p2 "(2c3c)4d"

# Stud - fifth street（5 張：2 暗 + 3 明）
poker-equity stud --p1 "(AsAd)QcJsTh" --p2 "(KcKd)Q9c8s7s"

# Stud Hi-Lo - sixth street（6 張：2 暗 + 4 明）
poker-equity stud8 --p1 "(2cAh)3d4d5s6h" --p2 "(KsQs)Js2sTc9c"
```

### Draw 系列
```bash
# 2-7 TD 第一次抽牌前
poker-equity 27td --p1 "2c3d4s7h8c" --p2 "AsAhKcKdQc" --draws-left 3

# NL 2-7 SD 抽牌前
poker-equity 27sd --p1 "2c3d5s7hKh" --p2 "AcKdQsJh9c" --draws-left 1
```

---

## 7. 容錯與錯誤訊息

### Parser 應接受
- 大小寫混合：`AsKs`、`asks`、`AsKS` 都 OK
- 但**內部正規化**為大寫 rank + 小寫 suit：`AsKs`

### Parser 應拒絕
- 重複牌：`AsAs` → 錯
- 無效 rank：`1s`、`Ws` → 錯
- 無效 suit：`Ax` → 錯
- 張數不對：Hold'em 只給 1 張、PLO 給 3 張 → 錯
- 已被其他玩家用掉：P1 拿 AsKs、P2 拿 Asxx → 錯

### 錯誤訊息中文化
```
錯誤：AsAs 中含重複牌（兩張黑桃 A）
錯誤：玩家 1 必須有 4 張手牌（PLO），目前只給 3 張
錯誤：「Bs」不是有效的牌（B 不是合法 rank）
```

---

## 8. JSON Input（給 AI 用）

更精確的 JSON 格式（給 Claude Code 等）：

```json
{
  "game": "stud8",
  "players": {
    "p1": {
      "hole_cards": ["2c", "Ah"],
      "up_cards": ["3d", "4d", "5s"]
    },
    "p2": {
      "hole_cards": ["Ks", "Qs"],
      "up_cards": ["Js", "2s", "Tc"]
    }
  },
  "trials": 10000
}
```

詳見 `api_for_ai.md`。

---

## 9. 常見錯誤

### ❌ 錯
- `10c`（用 10 不用 T）→ 應 `Tc`
- `As Kd`（含空格）→ 應 `AsKd`
- `As-Kd`（含分隔）→ 應 `AsKd`
- `AsKs Qc`（Stud 沒括號）→ 應 `(AsKs)Qc`
- `BsXc`（無效字符）

### ✅ 對
- `AsKs`、`(AsKs)Qc`、`AsKsQsJs`（PLO 4 張）

---

## 10. 與其他工具的差異

| 工具 | Card 格式 | 例 |
|---|---|---|
| **本專案** | `As`、`AsKs`、`(AsKs)Qc` | `AsKs` |
| PokerStove | `As Kd` 含空格 | `As Kd` |
| Equilab | `AsKs` 無空格 | `AsKs` |
| PokerNews 文章 | `A♠ K♠`（Unicode）| `A♠K♠` |

**本專案參考 Equilab / PokerKit 風格，但加入 Stud 括號標記**。
