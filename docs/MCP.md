# MCP Server Setup

把 Mix Game Equity Calculator 包成 **Model Context Protocol (MCP)** server，
讓 Claude Code（或任何 MCP client）能直接呼叫 21 款撲克遊戲的 equity 計算
+ strategy-compare 工具。

---

## 安裝

```bash
pip install -e .       # 安裝 calculator 本身
pip install mcp        # MCP SDK（已加到 requirements）
```

---

## Claude Code 設定

於 **專案根目錄** 建 `.mcp.json`：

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

如要全域可用（所有 Claude Code session）：

**Windows**：`%USERPROFILE%\.claude\settings.json`
**Mac/Linux**：`~/.claude/settings.json`

裡面加 `mcpServers` 同 block。

啟動 Claude Code 後，server 自動載入，可以用 `/mcp` 確認。

---

## 11 個 MCP Tools

| Tool | 涵蓋遊戲 |
|---|---|
| `equity_holdem` | NLHE / LHE |
| `equity_omaha_4card` | PLO / LO8 |
| `equity_omaha_5card` | PLO5 / Big O / Courchevel / Courchevel8 |
| `equity_stud` | Stud / Stud8 / Studhl / Razz |
| `equity_27_draw` | 27td / 27sd |
| `equity_a5_draw` | a5td / a5sd |
| `equity_5card_draw_hi` | draw5h |
| `equity_badugi` | Badugi / Badacey / Badeucey |
| `equity_archie` | Archie |
| `equity_drawmaha` | Drawmaha (3 hand-side 變體) |
| `strategy_compare` | 通用換牌策略比較工具（10 款 draw-style）|

涵蓋全 **21 款** game。

---

## 使用範例（透過 Claude Code）

問 Claude：

> 「算一下 NLHE AsKs vs QcQd preflop equity」

Claude 自動呼叫：

```python
equity_holdem(
    game="nlhe",
    p1="AsKs",
    p2="QcQd",
    trials=10000,
)
```

回傳 dict 含 results array（per player win/tie/lose）、trials、exact 等。

---

## 進階範例

**Range vs Range：**
> 「PLO AAxx vs A2xx + 9 高 board，誰優？」
```python
equity_omaha_4card(
    game="plo",
    p1="AAxx",
    p2="A2xx",
    board="9d8d7d",
    trials=5000,
)
```

**策略比較：**
> 「Drawmaha 27 我拿 5s5cQdQh+xx，board 9d6h4s，對手 1card-to-T，我該怎麼換？」
```python
strategy_compare(
    game="drawmaha",
    p1="1card-to-10",
    p2="5s5cQdQhxx",
    draws_left=1,
    hand_side="27",
    board="9d6h4s",
    target_player="p2",
    trials=5000,
)
```
回傳依 equity 排序的 32 種策略 ranking + 最佳策略推薦。

---

## Tools 詳細參數

每個 tool 都有完整 docstring 含 param 說明、range syntax、回傳結構。
Claude 在 MCP 連線時會自動 fetch schema，使用上等同 native function。

CLI subcommands 與 MCP tools 一對一：

| CLI | MCP Tool |
|---|---|
| `poker-equity nlhe ...` | `equity_holdem(game="nlhe", ...)` |
| `poker-equity plo ...` | `equity_omaha_4card(game="plo", ...)` |
| `poker-equity plo5 ...` | `equity_omaha_5card(game="plo5", ...)` |
| `poker-equity bigo ...` | `equity_omaha_5card(game="bigo", ...)` |
| `poker-equity strategy-compare ...` | `strategy_compare(...)` |

---

## 開發 / 測試

直接 import + call：

```python
from poker_equity.mcp_server import equity_holdem
r = equity_holdem(game="nlhe", p1="AsKs", p2="QcQd", trials=1000)
```

列出 tools：
```python
import asyncio
from poker_equity.mcp_server import mcp
tools = asyncio.run(mcp.list_tools())
for t in tools:
    print(t.name, "-", t.description.split("\n")[0])
```

---

## Trust 級別

✅ MCP server 已驗證：
- 11/11 tools register OK
- equity_holdem / equity_drawmaha 實際呼叫驗證輸出與 CLI 等同
- 全 calculator regression（495 tests）不受影響

🟡 SSE transport（HTTP 模式）未測試（FastMCP 預設 stdio，對 Claude Code 足夠）。
