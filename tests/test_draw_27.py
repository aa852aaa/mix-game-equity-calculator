"""2-7 Lowball Draw 系列測試（27td + 27sd）。

注意：equity 對 draw policy 敏感，故測試以「定性」為主，不追求精確值。
"""

import pytest

from poker_equity.games import draw_27


def _td(p1, p2, draws_left=3, policy="heuristic", trials=2000, seed=42):
    inp = draw_27.parse_draw_input(
        p_hands={"p1": p1, "p2": p2},
        draws_left=draws_left,
        max_draws=3,
        policy_name=policy,
        trials=trials,
        seed=seed,
    )
    return draw_27.calc_27_draw_equity(inp, "27td")


def _sd(p1, p2, draws_left=1, policy="heuristic", trials=2000, seed=42):
    inp = draw_27.parse_draw_input(
        p_hands={"p1": p1, "p2": p2},
        draws_left=draws_left,
        max_draws=1,
        policy_name=policy,
        trials=trials,
        seed=seed,
    )
    return draw_27.calc_27_draw_equity(inp, "27sd")


class TestPolicies:
    def test_basic_policy_pats_always(self):
        p = draw_27.BasicPolicy()
        # 任何牌都 stand pat
        assert p.decide(["As", "Kd", "Qc", "Jh", "Tc"], draws_left=3) == []

    def test_heuristic_recognizes_made_low(self):
        p = draw_27.HeuristicPolicy()
        # 2-3-4-5-7 rainbow = Number One, should pat
        assert p.decide(["2c", "3d", "4s", "5h", "7c"], draws_left=3) == []

    def test_heuristic_discards_high_cards(self):
        p = draw_27.HeuristicPolicy()
        # 2-3-4-A-K → 應該丟 A 和 K（indices 3, 4）
        result = p.decide(["2c", "3d", "4s", "Ah", "Kc"], draws_left=3)
        assert 3 in result and 4 in result

    def test_pat_or_draw1_pats_made_8(self):
        p = draw_27.PatOrDraw1Policy()
        # 2-3-4-5-8 = made 8-low → pat
        assert p.decide(["2c", "3d", "4s", "5h", "8c"], draws_left=3) == []

    def test_pat_or_draw1_drops_one(self):
        p = draw_27.PatOrDraw1Policy()
        # 含 K → 丟 K（最高）
        result = p.decide(["2c", "3d", "4s", "5h", "Kc"], draws_left=3)
        assert result == [4]


class TestMadeLowDetection:
    def test_number_one(self):
        assert draw_27._is_made_low(["2c", "3d", "4s", "5h", "7c"], 8)

    def test_pair_disqualifies(self):
        assert not draw_27._is_made_low(["2c", "2d", "4s", "5h", "7c"], 8)

    def test_straight_disqualifies(self):
        # 2-3-4-5-6 順子
        assert not draw_27._is_made_low(["2c", "3d", "4s", "5h", "6c"], 8)

    def test_flush_disqualifies(self):
        assert not draw_27._is_made_low(["2c", "3c", "4c", "5c", "7c"], 8)

    def test_a_is_high(self):
        # A-2-3-4-5 在 2-7 中是 A-high（A=14），不是 low
        assert not draw_27._is_made_low(["2c", "3d", "4s", "5h", "Ac"], 8)

    def test_too_high(self):
        # 9-low 超過 threshold 8
        assert not draw_27._is_made_low(["2c", "3d", "4s", "5h", "9c"], 8)


class TestPlay:
    def test_pat_number_one_dominates(self):
        """2-3-4-5-7 (Number One) vs trip A 應該大幅領先。"""
        r = _td("2c3d4s5h7c", "AsAdAhKcKd", draws_left=3, trials=1500)
        p1_win = r["results"][0]["win"]
        # P1 已經是 nuts，3 次抽都不換 → 幾乎必贏
        assert p1_win > 0.95, f"Number One vs AAA KK p1.win={p1_win}"

    def test_one_card_draw_to_seven_strong(self):
        """4 張到 7 (2-3-4-7) 抽 1 張 → 強牌。"""
        r = _sd("2c3d4s7hKh", "AsAdAhKcKd", draws_left=1, trials=1500)
        p1_win = r["results"][0]["win"]
        # 對 trip A 二段牌，P1 實際算 1-card to 7-low ~ 11/47, 1-card to 8-low more
        # 預期 70-90% 範圍
        assert p1_win > 0.6, f"4-to-7 draw 1 vs trip A p1.win={p1_win}"

    def test_zero_draws_just_showdown(self):
        """draws_left=0：直接攤牌、不模擬。"""
        # 7-5-4-3-2 vs 8-7-6-5-4 → P1 (Number One) 贏 P2 (rough 8 with straight!)
        # wait 8-7-6-5-4 是順子，P2 直接 disqualify low
        # 換個：P1 7-5-4-3-2 vs P2 = 8-6-4-3-2 (8-low)
        r = _td("2c3d4s5h7c", "2h3c4d6s8c", draws_left=0, trials=500)
        p1_win = r["results"][0]["win"]
        # 完全攤牌，P1 必贏
        assert p1_win == 1.0, f"draws=0 attempts: p1.win={p1_win}"


class TestPolicyComparison:
    def test_different_policies_give_different_equity(self):
        """不同 policy 應產生不同 equity（證明 policy 真的有用）。"""
        r_basic = _td("2c3d4s5hKc", "AsAdAhKsKd", draws_left=3, policy="basic", trials=1000)
        r_heur = _td("2c3d4s5hKc", "AsAdAhKsKd", draws_left=3, policy="heuristic", trials=1000)
        # Basic 永遠 pat，所以 P1 K-low 不會改善
        # Heuristic 會丟 K 抽新牌
        # 兩者 equity 應有差異
        assert r_basic["results"][0]["win"] != r_heur["results"][0]["win"]


class TestSeedReproducibility:
    def test_same_seed(self):
        r1 = _td("2c3d4s7hKh", "AsAdAhKcKd", trials=500, seed=99)
        r2 = _td("2c3d4s7hKh", "AsAdAhKcKd", trials=500, seed=99)
        assert r1["results"][0]["win"] == r2["results"][0]["win"]
