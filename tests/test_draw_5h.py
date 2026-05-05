"""5-card Draw High 測試。"""

import pytest

from poker_equity.exceptions import WrongCardCountError
from poker_equity.games import draw_5h


def _eq(p1, p2, draws_left=1, trials=2000, seed=42, policy="heuristic"):
    inp = draw_5h.parse_draw5h_input(
        p_hands={"p1": p1, "p2": p2},
        draws_left=draws_left,
        max_draws=1,
        policy_name=policy,
        trials=trials,
        seed=seed,
    )
    return draw_5h.calc_draw5h_equity(inp)


# ---- Hand category 偵測 ----


class TestHandCategory:
    def test_royal_flush(self):
        assert draw_5h._hand_category(["As", "Ks", "Qs", "Js", "Ts"]) == "straight_flush"

    def test_straight_flush(self):
        assert draw_5h._hand_category(["9s", "8s", "7s", "6s", "5s"]) == "straight_flush"

    def test_quads(self):
        assert draw_5h._hand_category(["As", "Ah", "Ad", "Ac", "Ks"]) == "quads"

    def test_full_house(self):
        assert draw_5h._hand_category(["As", "Ah", "Ad", "Ks", "Kh"]) == "full_house"

    def test_flush(self):
        assert draw_5h._hand_category(["As", "Ks", "9s", "5s", "2s"]) == "flush"

    def test_straight(self):
        assert draw_5h._hand_category(["9c", "8d", "7s", "6h", "5c"]) == "straight"

    def test_wheel_straight(self):
        """A-2-3-4-5（wheel）算 straight。"""
        assert draw_5h._hand_category(["Ah", "2c", "3d", "4s", "5h"]) == "straight"

    def test_trips(self):
        assert draw_5h._hand_category(["As", "Ah", "Ad", "Ks", "2h"]) == "trips"

    def test_two_pair(self):
        assert draw_5h._hand_category(["As", "Ah", "Ks", "Kh", "2c"]) == "two_pair"

    def test_pair(self):
        assert draw_5h._hand_category(["As", "Ah", "Ks", "9c", "2d"]) == "pair"

    def test_high_card(self):
        assert draw_5h._hand_category(["As", "Kh", "9c", "5d", "2c"]) == "high_card"


# ---- Policy 行為 ----


class TestPolicies:
    def test_basic_pat_always(self):
        p = draw_5h.Draw5hBasicPolicy()
        assert p.decide(["As", "Kh", "9c", "5d", "2c"], 1) == []
        assert p.decide(["As", "Ah", "Ad", "Ac", "Ks"], 1) == []

    def test_heuristic_pats_straight_flush(self):
        p = draw_5h.Draw5hHeuristicPolicy()
        assert p.decide(["As", "Ks", "Qs", "Js", "Ts"], 1) == []

    def test_heuristic_pats_full_house(self):
        p = draw_5h.Draw5hHeuristicPolicy()
        assert p.decide(["As", "Ah", "Ad", "Ks", "Kh"], 1) == []

    def test_heuristic_pats_flush(self):
        p = draw_5h.Draw5hHeuristicPolicy()
        assert p.decide(["As", "Ks", "9s", "5s", "2s"], 1) == []

    def test_heuristic_pats_straight(self):
        p = draw_5h.Draw5hHeuristicPolicy()
        assert p.decide(["9c", "8d", "7s", "6h", "5c"], 1) == []

    def test_heuristic_trips_discard_2(self):
        p = draw_5h.Draw5hHeuristicPolicy()
        result = p.decide(["As", "Ah", "Ad", "Ks", "2h"], 1)
        # 留 As Ah Ad、換 Ks 2h（index 3, 4）
        assert sorted(result) == [3, 4]

    def test_heuristic_two_pair_discard_kicker(self):
        p = draw_5h.Draw5hHeuristicPolicy()
        result = p.decide(["As", "Ah", "Ks", "Kh", "2c"], 1)
        # 留兩對、換 2c（index 4）
        assert result == [4]

    def test_heuristic_pair_discard_3(self):
        p = draw_5h.Draw5hHeuristicPolicy()
        result = p.decide(["As", "Ah", "Ks", "9c", "2d"], 1)
        # 留 AA、換 Ks 9c 2d（index 2, 3, 4）
        assert sorted(result) == [2, 3, 4]

    def test_heuristic_4flush_discard_odd(self):
        """4 張 spade + 1 張 club → 換 club。"""
        p = draw_5h.Draw5hHeuristicPolicy()
        result = p.decide(["As", "Ks", "9s", "5s", "2c"], 1)
        # 換 2c（index 4）
        assert result == [4]

    def test_heuristic_high_card_keep_top2(self):
        """高牌 + 兩張 ≥J → 留兩張高、換 3。"""
        p = draw_5h.Draw5hHeuristicPolicy()
        result = p.decide(["As", "Kh", "9c", "5d", "2c"], 1)
        # 留 As, Kh（index 0, 1），換 index 2, 3, 4
        assert sorted(result) == [2, 3, 4]

    def test_heuristic_high_card_only_top1_when_no_picture(self):
        """高牌只一張 ≥J → 只留 1 張、換 4。"""
        p = draw_5h.Draw5hHeuristicPolicy()
        result = p.decide(["As", "9h", "8c", "5d", "2c"], 1)
        # 留 As、換其餘 4 張
        assert sorted(result) == [1, 2, 3, 4]

    def test_pair_or_better_pats_pair(self):
        p = draw_5h.Draw5hPairOrBetterPolicy()
        assert p.decide(["As", "Ah", "Ks", "9c", "2d"], 1) == []

    def test_pair_or_better_high_card_changes_3(self):
        p = draw_5h.Draw5hPairOrBetterPolicy()
        result = p.decide(["As", "Kh", "9c", "5d", "2c"], 1)
        assert sorted(result) == [2, 3, 4]


# ---- Showdown (draws=0) ----


class TestShowdown:
    def test_quads_beats_full_house(self):
        r = _eq("AsAhAdAcKs", "KhKdKcQsQh", draws_left=0, trials=200)
        assert r["results"][0]["win"] == 1.0

    def test_royal_beats_quads(self):
        r = _eq("AsKsQsJsTs", "AhAdAcKhQh", draws_left=0, trials=200)
        assert r["results"][0]["win"] == 1.0

    def test_full_house_beats_flush(self):
        r = _eq("AsAhAdKsKh", "QcJc9c5c2c", draws_left=0, trials=200)
        assert r["results"][0]["win"] == 1.0

    def test_aa_beats_kk_pair_only(self):
        """Pair AA + KQJ vs Pair KK + 432 → AA win。"""
        r = _eq("AsAh2c3d4h", "KsKh5c6d7h", draws_left=0, trials=200)
        assert r["results"][0]["win"] == 1.0


# ---- 1-draw scenarios ----


class TestWithDraws:
    def test_aa_vs_kk_with_draw(self):
        """AA + 高 vs KK + 高，1 draw → AA 仍大幅領先。"""
        r = _eq("AsAh2c3d4h", "KsKh5c6d7h", draws_left=1, trials=2000, seed=42)
        # AA 對 KK 在 1-draw 仍應 dominating（變 trips 機率類似，但 AA > KK 永遠）
        assert r["results"][0]["win"] > 0.65

    def test_pat_royal_vs_random(self):
        """已成 royal flush，對 random 5 張 1-draw → 必贏。"""
        r = _eq("AsKsQsJsTs", "xxxxxxxxxx", draws_left=1, trials=500, seed=42)
        assert r["results"][0]["win"] > 0.99

    def test_quads_vs_random(self):
        """Quads 對 random，1 draw → 接近必贏（除非對手 royal/SF）。"""
        r = _eq("AsAhAdAc2c", "xxxxxxxxxx", draws_left=1, trials=500, seed=42)
        assert r["results"][0]["win"] > 0.95

    def test_high_card_vs_random_50_50(self):
        """無對子 vs random 5 張 1-draw → 接近 50/50。"""
        r = _eq("AsKh9c5d2c", "xxxxxxxxxx", draws_left=1, trials=2000, seed=42)
        # 高牌對 random 在 1-draw 略微優勢（A high 起手）
        assert 0.35 < r["results"][0]["win"] < 0.65


# ---- Reproducibility ----


class TestReproducibility:
    def test_same_seed(self):
        r1 = _eq("AsAh2c3d4h", "KsKh5c6d7h", draws_left=1, trials=300, seed=99)
        r2 = _eq("AsAh2c3d4h", "KsKh5c6d7h", draws_left=1, trials=300, seed=99)
        assert r1["results"][0]["win"] == r2["results"][0]["win"]


# ---- Validation ----


class TestValidation:
    def test_wrong_count(self):
        with pytest.raises(WrongCardCountError):
            draw_5h.parse_draw5h_input(
                p_hands={"p1": "AsKs", "p2": "xxxxxxxxxx"},
                draws_left=1,
                max_draws=1,
            )

    def test_too_many_cards(self):
        with pytest.raises(WrongCardCountError):
            draw_5h.parse_draw5h_input(
                p_hands={"p1": "AsKsQsJsTs9s", "p2": "xxxxxxxxxx"},
                draws_left=1,
                max_draws=1,
            )

    def test_only_one_player(self):
        from poker_equity.exceptions import MissingPlayerError
        with pytest.raises(MissingPlayerError):
            draw_5h.parse_draw5h_input(
                p_hands={"p1": "AsKsQsJsTs"},
                draws_left=1,
                max_draws=1,
            )
