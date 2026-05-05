"""輸出格式化：人類友善表格 vs JSON。

兩者吃同樣的 result dict（從 games/*.py 回傳），不同 formatter 印出去。
"""

from __future__ import annotations

import json
import sys
from typing import Any

from rich.console import Console
from rich.table import Table

console = Console()


def format_human(result: dict[str, Any]) -> None:
    """印彩色表格給人類看。

    Args:
        result: 各 game module 回傳的標準 dict（見 docs/api_for_ai.md）。
    """
    game = result.get("game", "?")
    trials = result.get("trials", 0)
    elapsed = result.get("elapsed_seconds", 0)
    exact = result.get("exact", False)
    board = result.get("board", "")
    board_street = result.get("board_street", "")
    draws_left = result.get("draws_left")
    policy = result.get("policy")

    # Title 含 board（如有）
    title_parts = [f"[bold cyan]{game.upper()}[/bold cyan] equity"]
    if board:
        # 把連寫 board 拆成空格分隔好讀：JsTd2c → Js Td 2c
        board_pretty = " ".join(board[i : i + 2] for i in range(0, len(board), 2))
        street_label = f" ({board_street})" if board_street else ""
        title_parts.append(f"\n[yellow]Board: [bold]{board_pretty}[/bold][/yellow]{street_label}")
    elif board_street == "preflop":
        title_parts.append(f"\n[dim](preflop, no board)[/dim]")
    if draws_left is not None:
        # Draw 系列：顯示剩餘抽牌數 + policy
        title_parts.append(
            f"\n[yellow]Draws left: [bold]{draws_left}[/bold][/yellow] · "
            f"policy: [bold]{policy}[/bold]"
        )
    title = "".join(title_parts)

    subtitle = f"{trials:,} {'enumerations' if exact else 'trials'} · {elapsed:.2f}s"
    if result.get("seed") is not None:
        subtitle += f" · seed={result['seed']}"

    table = Table(title=title, caption=subtitle, show_lines=True)

    # 判斷 schema：split-pot 結構或一般 win/tie
    is_split = any("scoop" in r for r in result.get("results", []))

    if is_split:
        # Drawmaha 的 split 是 board/hand 而非 hi/lo（用 board_only key 偵測）
        is_drawmaha = any("board_only" in r for r in result.get("results", []))
        # Archie 有 no_qual_split outcome（雙無 qualify 時平分），其他 split games 沒有
        has_no_qual = any("no_qual_split" in r for r in result.get("results", []))

        # 欄位名依 schema 切換
        col_a_label = "Board only %" if is_drawmaha else "Hi only %"
        col_b_label = "Hand only %" if is_drawmaha else "Lo only %"

        table.add_column("Player", style="bold")
        table.add_column("Hand", style="cyan")
        table.add_column("Scoop %", justify="right", style="green")
        table.add_column("Shared %", justify="right", style="cyan")
        table.add_column(col_a_label, justify="right")
        table.add_column(col_b_label, justify="right")
        table.add_column("Quart %", justify="right", style="yellow")
        if has_no_qual:
            table.add_column("NoQual %", justify="right", style="blue")
        table.add_column("Zero %", justify="right", style="dim")
        table.add_column("Equity %", justify="right", style="bold magenta")

        for r in result["results"]:
            if is_drawmaha:
                col_a_val = r.get("board_only", 0)
                col_b_val = r.get("hand_only", 0)
                quartered = r.get("quartered_board", 0) + r.get("quartered_hand", 0)
            else:
                col_a_val = r.get("hi_only", 0)
                col_b_val = r.get("lo_only", 0)
                quartered = r.get("quartered_hi", 0) + r.get("quartered_lo", 0)
            row = [
                r["player"].upper(),
                _hand_str(r),
                f"{r.get('scoop', 0) * 100:.2f}",
                f"{r.get('shared_both', 0) * 100:.2f}",
                f"{col_a_val * 100:.2f}",
                f"{col_b_val * 100:.2f}",
                f"{quartered * 100:.2f}",
            ]
            if has_no_qual:
                row.append(f"{r.get('no_qual_split', 0) * 100:.2f}")
            row.append(f"{r.get('zero', 0) * 100:.2f}")
            row.append(f"{r.get('equity', 0) * 100:.2f}")
            table.add_row(*row)
    else:
        table.add_column("Player", style="bold")
        table.add_column("Hand", style="cyan")
        table.add_column("Win %", justify="right", style="green")
        table.add_column("Tie %", justify="right", style="yellow")
        table.add_column("Lose %", justify="right", style="red")
        for r in result["results"]:
            table.add_row(
                r["player"].upper(),
                _hand_str(r),
                f"{r.get('win', 0) * 100:.2f}",
                f"{r.get('tie', 0) * 100:.2f}",
                f"{r.get('lose', 0) * 100:.2f}",
            )

    console.print(table)

    # 警告（如果有）
    for w in result.get("warnings", []):
        console.print(f"[yellow]⚠ {w}[/yellow]")


def _hand_str(player_result: dict[str, Any]) -> str:
    """從 player result dict 拼出 hand 顯示字串。"""
    if "hand" in player_result:
        return player_result["hand"]
    if "hole_cards" in player_result:
        down = "".join(player_result.get("hole_cards", []))
        up = "".join(player_result.get("up_cards", []))
        if down:
            return f"({down}){up}"
        return up
    return "?"


def format_json(result: dict[str, Any]) -> None:
    """純 JSON 輸出（給 AI 用）。"""
    print(json.dumps(result, ensure_ascii=False, indent=2))


def format_error_human(error: dict[str, Any]) -> None:
    """印錯誤訊息給人類。"""
    console.print(f"[bold red]錯誤[/bold red]：{error['message']}")
    if error.get("code"):
        console.print(f"  [dim]Code: {error['code']}[/dim]")


def format_error_json(error: dict[str, Any]) -> None:
    """JSON 模式的錯誤輸出。"""
    payload = {
        "error": True,
        "code": error.get("code", "INTERNAL_ERROR"),
        "message": error["message"],
        "english": error.get("english", error["message"]),
        "details": error.get("details", {}),
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stdout)
