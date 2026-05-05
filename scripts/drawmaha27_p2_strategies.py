"""比較 Drawmaha 27 中 P2 不同換牌策略的 equity。

Setup（hardcoded for this analysis）：
- P1: 1card-to-T (range)
- P2: 5s 5c Qd Qh + 1 unknown
- Board: 9d 6h 4s (flop)
- draws-left: 1
- P1 用 heuristic policy；P2 嘗試各 fixed discard 策略

P2 hand index：0=5s, 1=5c, 2=Qd, 3=Qh, 4=unknown

執行：python scripts\drawmaha27_p2_strategies.py
"""

from __future__ import annotations

import sys

# UTF-8 console for Windows
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass

from poker_equity.games import drawmaha


# ----- Strategies to compare -----
# (label, discard_indices, description)

STRATEGIES = [
    ("Pat (不換)", [], "保留 5s5cQdQh + unknown"),
    ("Drop unknown only", [4], "保留 55QQ"),
    ("Drop 1 Q", [2], "保留 55Q + unknown"),
    ("Drop QQ", [2, 3], "保留 55 + unknown"),
    ("Drop 55", [0, 1], "保留 QQ + unknown"),
    ("Drop 55 + unknown", [0, 1, 4], "保留 QQ + 2 new"),
    ("Drop QQ + unknown", [2, 3, 4], "保留 55 + 2 new"),
    ("Drop 1Q + unknown", [2, 4], "保留 55Q + 2 new"),
    ("Keep one 5 (drop 5c+QQ+unk)", [1, 2, 3, 4], "保留 1 張 5s + 4 new（攻 lo + 留 1 lo card）"),
    ("Drop both pairs (55+QQ)", [0, 1, 2, 3], "保留 unknown + 4 new"),
    ("Drop all (5 cards)", [0, 1, 2, 3, 4], "全換 5 張"),
]


def compare_strategies(
    p1_hand: str = "1card-to-10",
    p2_hand: str = "5s5cQdQhxx",
    board: str = "9d6h4s",
    draws_left: int = 1,
    hand_side: str = "27",
    trials: int = 5_000,
    seed: int = 42,
) -> None:
    """跑各 P2 策略，輸出 equity 比較表。"""
    print("=" * 130)
    print("Drawmaha 27 — P2 換牌策略比較")
    print(f"  P1: {p1_hand}    P2: {p2_hand}    Board: {board}    draws-left: {draws_left}")
    print(f"  Trials: {trials:,}    Seed: {seed}    P1 policy: heuristic    Hand side: {hand_side}")
    print("=" * 130)
    print(
        f"{'Strategy':<32} {'Discard':<14} "
        f"{'Equity':>7} {'Scoop':>7} {'Hand':>7} {'Board':>7} {'Split':>7} {'Shared':>7} {'Quart':>7} {'Zero':>7}"
    )
    print("  Split = Hand + Board（pot 被 split 兩半，從 pot 視角）")
    print("  Shared = 個人在雙邊都拿到部分（multi-way tie，2-way 罕見）")
    print("-" * 130)

    results = []

    for label, discard_idx, desc in STRATEGIES:
        # P1 用 heuristic（default），P2 用 FixedDiscardPolicy
        per_player = {
            "p2": drawmaha.FixedDiscardPolicy(
                discard_indices=discard_idx,
                name=f"fixed-{discard_idx}",
            ),
        }
        inp = drawmaha.parse_drawmaha_input(
            p_hands={"p1": p1_hand, "p2": p2_hand},
            board_str=board,
            draws_left=draws_left,
            hand_side=hand_side,
            policy_name="heuristic",
            trials=trials,
            seed=seed,
        )
        # 注入 per-player policy override
        inp.per_player_policies = per_player

        r = drawmaha.calc_drawmaha_equity(inp)
        p2_result = r["results"][1]
        equity = p2_result["equity"] * 100
        scoop = p2_result["scoop"] * 100
        hand_only = p2_result["hand_only"] * 100
        board_only = p2_result["board_only"] * 100
        shared_both = p2_result["shared_both"] * 100
        quart = (p2_result["quartered_board"] + p2_result["quartered_hand"]) * 100
        zero = p2_result["zero"] * 100

        results.append({
            "label": label,
            "discard": discard_idx,
            "equity": equity,
            "scoop": scoop,
            "hand_only": hand_only,
            "board_only": board_only,
            "shared_both": shared_both,
            "quart": quart,
            "zero": zero,
            "desc": desc,
        })

        split_pot = hand_only + board_only  # pot 被 split 兩半
        idx_str = str(discard_idx) if discard_idx else "[]"
        print(
            f"{label:<32} {idx_str:<14} "
            f"{equity:>6.2f}% {scoop:>6.2f}% {hand_only:>6.2f}% {board_only:>6.2f}% "
            f"{split_pot:>6.2f}% {shared_both:>6.2f}% {quart:>6.2f}% {zero:>6.2f}%"
        )

    print("-" * 130)

    # 找出最佳策略
    best = max(results, key=lambda r: r["equity"])
    print(f"\n🏆 最佳策略：{best['label']}")
    print(f"   - Discard indices: {best['discard']}")
    print(f"   - P2 Equity: {best['equity']:.2f}%")
    print(f"   - 描述: {best['desc']}")

    # 排序輸出 top 3
    print("\nTop 3 策略：")
    sorted_results = sorted(results, key=lambda r: r["equity"], reverse=True)
    for i, r in enumerate(sorted_results[:3], 1):
        print(f"  {i}. {r['label']:<30} → {r['equity']:.2f}% equity")


if __name__ == "__main__":
    compare_strategies()
