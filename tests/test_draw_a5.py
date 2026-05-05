"""A-5 Lowball Draw 測試。"""

import pytest

from poker_equity.exceptions import WrongCardCountError
from poker_equity.games import draw_a5


def _td(p1, p2, draws_left=3, trials=1500, seed=42, policy="heuristic"):
    inp = draw_a5.parse_a5_draw_input(
        p_hands={"p1": p1, "p2": p2},
        draws_left=draws_left,
        max_draws=3,
        policy_name=policy,
        trials=trials,
        seed=seed,
    )
    return draw_a5.calc_a5_draw_equity(inp, "a5td")


def _sd(p1, p2, draws_left=1, trials=1500, seed=42, policy="heuristic"):
    inp = draw_a5.parse_a5_draw_input(
        p_hands={"p1": p1, "p2": p2},
        draws_left=draws_left,
        max_draws=1,
        policy_name=policy,
        trials=trials,
        seed=seed,
    )
    return draw_a5.calc_a5_draw_equity(inp, "a5sd")


class TestMadeLow:
    def test_wheel_is_pat(self):
        assert draw_a5._is_made_low_a5(["As", "2h", "3d", "4c", "5s"], 8)

    def test_6_low_is_pat(self):
        assert draw_a5._is_made_low_a5(["As", "2h", "3d", "4c", "6s"], 8)

    def test_pair_disqualifies(self):
        assert not draw_a5._is_made_low_a5(["As", "2h", "3d", "3c", "5s"], 8)

    def test_straight_does_not_disqualify(self):
        """A-5 中順子無害（與 2-7 不同）。"""
        # 23456 = straight → 但 A-5 中仍是 6-low（valid）
        assert draw_a5._is_made_low_a5(["2h", "3d", "4c", "5s", "6h"], 8)

    def test_flush_does_not_disqualify(self):
        """A-5 中同花無害。"""
        assert draw_a5._is_made_low_a5(["Ac", "2c", "3c", "4c", "5c"], 8)

    def test_too_high(self):
        assert not draw_a5._is_made_low_a5(["As", "2h", "3d", "4c", "9s"], 8)


class TestPolicies:
    def test_basic_pat_always(self):
        p = draw_a5.A5BasicPolicy()
        assert p.decide(["As", "Kd", "Qc", "Jh", "Tc"], 3) == []

    def test_heuristic_pats_wheel(self):
        p = draw_a5.A5HeuristicPolicy()
        assert p.decide(["As", "2h", "3d", "4c", "5s"], 3) == []

    def test_heuristic_pats_8_low(self):
        p = draw_a5.A5HeuristicPolicy()
        assert p.decide(["As", "2h", "3d", "4c", "8s"], 3) == []

    def test_heuristic_drops_high_cards(self):
        p = draw_a5.A5HeuristicPolicy()
        # A234 + K → 應該丟 K（index 4）
        result = p.decide(["As", "2h", "3d", "4c", "Kc"], 3)
        assert 4 in result

    def test_heuristic_keeps_ace(self):
        """A 是 low，永遠保留。"""
        p = draw_a5.A5HeuristicPolicy()
        result = p.decide(["As", "2h", "Kd", "Qc", "Jh"], 3)
        assert 0 not in result  # As 不應被丟


class TestPlay:
    def test_wheel_vs_random_dominates(self):
        """A-5 wheel vs random 5-card → 幾乎必贏（pat 不換）。"""
        r = _td("As2h3d4c5s", "xxxxxxxxxx", draws_left=3, trials=1000)
        assert r["results"][0]["win"] > 0.97

    def test_wheel_at_showdown_beats_6_low(self):
        """draws=0：wheel A2345 必贏 6-low (A2346)。"""
        r = _td("As2h3d4c5s", "Ah2c3s4d6h", draws_left=0, trials=500)
        assert r["results"][0]["win"] == 1.0

    def test_straight_a5_does_not_disqualify(self):
        """23456 在 A-5 中是 6-low（順子無害），不像 2-7 變廢。"""
        # P1 23456 vs P2 23457 → P1 6-low vs P2 7-low → P1 win
        r = _td("2h3d4c5s6h", "2c3s4d5d7c", draws_left=0, trials=500)
        # 注意：4d 與 5d 都用了 → 不衝突（不同 rank）
        # 修正：5s 與 5d 是不同花，不衝突
        assert r["results"][0]["win"] == 1.0

    def test_one_card_to_5_strong(self):
        """4 張 A-2-3-4 + 1 high，1-card draw to 5 → 強。"""
        r = _sd("As2h3d4cKh", "xxxxxxxxxx", draws_left=1, trials=1500)
        # 對 random，應該大幅領先
        assert r["results"][0]["win"] > 0.55


class TestSeedReproducibility:
    def test_same_seed(self):
        r1 = _td("As2h3d4cKh", "xxxxxxxxxx", trials=500, seed=99)
        r2 = _td("As2h3d4cKh", "xxxxxxxxxx", trials=500, seed=99)
        assert r1["results"][0]["win"] == r2["results"][0]["win"]


class TestValidation:
    def test_wrong_count(self):
        with pytest.raises(WrongCardCountError):
            draw_a5.parse_a5_draw_input(
                p_hands={"p1": "As2h3d", "p2": "xxxxxxxxxx"},
                draws_left=3,
                max_draws=3,
            )
