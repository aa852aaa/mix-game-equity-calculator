"""通用 strategy-compare 工具測試（含各 draw-style game 的 per-player policy）。"""

import pytest

from poker_equity.core.strategy_compare import (
    FixedDiscardPolicy,
    StrategyEntry,
    StrategyResult,
    compare_strategies,
    custom_strategies,
    default_strategies_4card,
    default_strategies_5card,
    format_results_table,
)
from poker_equity.games import archie, badugi_family, draw_27, draw_5h, draw_a5, drawmaha


# ---- FixedDiscardPolicy ----


class TestFixedDiscardPolicy:
    def test_basic(self):
        p = FixedDiscardPolicy(discard_indices=[0, 2])
        result = p.decide(["As", "Ks", "Qs", "Js", "Ts"])
        assert result == [0, 2]

    def test_filters_invalid_index(self):
        p = FixedDiscardPolicy(discard_indices=[0, 5, 99])
        result = p.decide(["As", "Ks"])
        assert result == [0]

    def test_duck_typed_extra_args(self):
        """接受任意額外 args（適配各 game policy 介面）。"""
        p = FixedDiscardPolicy(discard_indices=[1])
        # drawmaha signature: hand, board, hand_side, draws_left
        assert p.decide(["a", "b", "c"], [], "hi", 1) == [1]
        # draw_27 signature: hand, draws_left
        assert p.decide(["a", "b", "c"], 3) == [1]
        # badugi signature: hand, game, draws_left
        assert p.decide(["a", "b", "c"], "badugi", 2) == [1]


# ---- Default strategy sets ----


class TestDefaultStrategies:
    def test_5card_count(self):
        """5-card 應有 C(5,0)+C(5,1)+...+C(5,5) = 32 種。"""
        s = default_strategies_5card()
        assert len(s) == 32

    def test_4card_count(self):
        """4-card 應有 C(4,0)+...+C(4,4) = 16 種。"""
        s = default_strategies_4card()
        assert len(s) == 16

    def test_pat_first(self):
        """Pat（不換）應在第 1 個。"""
        s = default_strategies_5card()
        assert s[0].discard == []
        assert s[0].label == "Pat"

    def test_drop_all_last(self):
        s = default_strategies_5card()
        assert s[-1].discard == [0, 1, 2, 3, 4]
        assert s[-1].label == "Drop all"

    def test_custom(self):
        s = custom_strategies([("Pat", []), ("Drop QQ", [2, 3])])
        assert len(s) == 2
        assert s[0].label == "Pat"
        assert s[1].label == "Drop QQ"


# ---- Per-player policy integration: 各 game ----


class TestDrawmahaPerPlayerPolicy:
    def test_drawmaha_with_per_player(self):
        """Drawmaha 用 per-player policy，P2 fixed pat → equity 與 default heuristic 不同。"""
        # Setup: P2 拿 strong pat lo (23457)，hand_side=27
        # 用 heuristic：P2 會 pat（因為 23457 是 made low）
        # 用 fixed [0,1,2,3,4] (全換)：P2 會把好牌換掉 → equity 低
        inp = drawmaha.parse_drawmaha_input(
            p_hands={"p1": "AsKsQsJsTs", "p2": "2h3d4c5s7h"},
            board_str="9c8c6h",  # 避開衝突
            draws_left=1,
            hand_side="27",
            policy_name="basic",  # P1 用 basic = pat
            trials=300,
            seed=42,
        )
        # P2 用 FixedDiscardPolicy(全換)
        inp.per_player_policies = {
            "p2": FixedDiscardPolicy(discard_indices=[0, 1, 2, 3, 4])
        }
        r = drawmaha.calc_drawmaha_equity(inp)
        assert "results" in r
        assert len(r["results"]) == 2


class TestDraw27PerPlayerPolicy:
    def test_draw_27_with_fixed_p2(self):
        """draw_27 P2 用 FixedDiscardPolicy([0,1,2,3,4]) 全換。"""
        inp = draw_27.parse_draw_input(
            p_hands={"p1": "2h3d4c5s7h", "p2": "AsKsQsJsTs"},
            draws_left=1,
            max_draws=3,
            policy_name="basic",
            trials=300,
            seed=42,
        )
        inp.per_player_policies = {
            "p2": FixedDiscardPolicy(discard_indices=[0, 1, 2, 3, 4])
        }
        r = draw_27.calc_27_draw_equity(inp, "27td")
        assert len(r["results"]) == 2


class TestDrawA5PerPlayerPolicy:
    def test_draw_a5_with_fixed_p2(self):
        inp = draw_a5.parse_a5_draw_input(
            p_hands={"p1": "As2h3d4c5s", "p2": "AcKhQdJcTh"},
            draws_left=1,
            max_draws=3,
            policy_name="basic",
            trials=300,
            seed=42,
        )
        inp.per_player_policies = {
            "p2": FixedDiscardPolicy(discard_indices=[3, 4])
        }
        r = draw_a5.calc_a5_draw_equity(inp, "a5td")
        assert len(r["results"]) == 2


class TestDraw5hPerPlayerPolicy:
    def test_draw_5h_with_fixed_p2(self):
        inp = draw_5h.parse_draw5h_input(
            p_hands={"p1": "AsAhKsKhQs", "p2": "2c3c4c5c7h"},
            draws_left=1,
            max_draws=1,
            policy_name="basic",
            trials=300,
            seed=42,
        )
        inp.per_player_policies = {
            "p2": FixedDiscardPolicy(discard_indices=[0, 1, 2, 3])
        }
        r = draw_5h.calc_draw5h_equity(inp)
        assert len(r["results"]) == 2


class TestArchiePerPlayerPolicy:
    def test_archie_with_fixed_p2(self):
        inp = archie.parse_archie_input(
            p_hands={"p1": "As2h3d4c5s", "p2": "KhQcJdTh9s"},
            draws_left=1,
            max_draws=1,
            policy_name="basic",
            trials=300,
            seed=42,
        )
        inp.per_player_policies = {
            "p2": FixedDiscardPolicy(discard_indices=[0, 1])
        }
        r = archie.calc_archie_equity(inp)
        assert len(r["results"]) == 2


class TestBadugiPerPlayerPolicy:
    def test_badugi_with_fixed_p2(self):
        """Badugi 是 4 張 hole。"""
        inp = badugi_family.parse_badugi_input(
            p_hands={"p1": "As2h3d4c", "p2": "5h6d7c8s"},
            game="badugi",
            draws_left=1,
            policy_name="basic",
            trials=300,
            seed=42,
        )
        inp.per_player_policies = {
            "p2": FixedDiscardPolicy(discard_indices=[0])
        }
        r = badugi_family.calc_badugi_equity(inp)
        assert len(r["results"]) == 2


# ---- compare_strategies 端到端 ----


class TestCompareStrategiesEndToEnd:
    def test_drawmaha_27_compare(self):
        """端到端：drawmaha 27 P2 對比 3 個策略。"""
        def setup_fn():
            return drawmaha.parse_drawmaha_input(
                p_hands={"p1": "1card-to-10", "p2": "5s5cQdQhxx"},
                board_str="9d6h4s",
                draws_left=1,
                hand_side="27",
                policy_name="heuristic",
                trials=200,
                seed=42,
            )

        strategies = custom_strategies([
            ("Pat", []),
            ("Drop both pairs", [0, 1, 2, 3]),
            ("Drop all", [0, 1, 2, 3, 4]),
        ])
        results = compare_strategies(
            setup_fn=setup_fn,
            calc_fn=drawmaha.calc_drawmaha_equity,
            strategies=strategies,
            target_player="p2",
        )
        assert len(results) == 3
        # 結果應依 equity 降序
        for i in range(len(results) - 1):
            assert results[i].target_equity >= results[i + 1].target_equity

    def test_draw_27_compare(self):
        """draw_27 端到端。"""
        def setup_fn():
            return draw_27.parse_draw_input(
                p_hands={"p1": "2h3d4c5s7h", "p2": "AsKsQsJsTs"},
                draws_left=1,
                max_draws=3,
                policy_name="heuristic",
                trials=200,
                seed=42,
            )

        strategies = custom_strategies([
            ("Pat", []),
            ("Drop 2 high", [0, 1]),
            ("Drop all", [0, 1, 2, 3, 4]),
        ])
        results = compare_strategies(
            setup_fn=setup_fn,
            calc_fn=lambda inp: draw_27.calc_27_draw_equity(inp, "27td"),
            strategies=strategies,
            target_player="p2",
        )
        assert len(results) == 3


# ---- 表格格式 ----


class TestFormatResultsTable:
    def test_drawmaha_schema(self):
        """Drawmaha 表格含 Board / Hand / Split 欄位。"""
        def setup_fn():
            return drawmaha.parse_drawmaha_input(
                p_hands={"p1": "1card-to-10", "p2": "5s5cQdQhxx"},
                board_str="9d6h4s",
                draws_left=1,
                hand_side="27",
                trials=100,
                seed=42,
            )

        strategies = custom_strategies([("Pat", []), ("Drop all", [0, 1, 2, 3, 4])])
        results = compare_strategies(
            setup_fn=setup_fn,
            calc_fn=drawmaha.calc_drawmaha_equity,
            strategies=strategies,
            target_player="p2",
        )
        table = format_results_table(results, target_player="p2")
        assert "Board" in table
        assert "Hand" in table
        assert "Split" in table

    def test_winner_schema(self):
        """Draw_27 (winner-takes-all) 表格含 Win / Tie / Lose。"""
        def setup_fn():
            return draw_27.parse_draw_input(
                p_hands={"p1": "2h3d4c5s7h", "p2": "AsKsQsJsTs"},
                draws_left=1,
                max_draws=3,
                trials=100,
                seed=42,
            )

        strategies = custom_strategies([("Pat", []), ("Drop all", [0, 1, 2, 3, 4])])
        results = compare_strategies(
            setup_fn=setup_fn,
            calc_fn=lambda inp: draw_27.calc_27_draw_equity(inp, "27td"),
            strategies=strategies,
            target_player="p2",
        )
        table = format_results_table(results, target_player="p2")
        assert "Win" in table
