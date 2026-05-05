"""Mix Game Equity Calculator - WSOP PPC 9 款撲克遊戲 equity 計算。

主要 modules:
- `core.card`：Card 與 Hand 解析
- `core.output`：人類表格與 JSON 輸出
- `games.holdem`：NLHE / LHE
- `games.omaha`：PLO / LO8（Phase 2）
- `games.stud`：Stud / Stud8 / Razz（Phase 3）
- `games.draw_27`：2-7 TD / 2-7 SD（Phase 4）
- `cli`：CLI 主入口
"""

__version__ = "0.1.0"
__all__ = ["__version__"]
