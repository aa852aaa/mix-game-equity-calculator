"""Archie（5-card Draw Hi-Lo Split + 雙 qualifier）測試。"""

import pytest

from poker_equity.exceptions import MissingPlayerError, WrongCardCountError
from poker_equity.games import archie


def _eq(
    p1, p2, draws_left=0, trials=1000, seed=42, policy="basic",
    hi_qualifier=6, no_qualifier_rule="split",
):
    """draws_left=0 + basic policy → showdown 純評估。"""
    inp = archie.parse_archie_input(
        p_hands={"p1": p1, "p2": p2},
        draws_left=draws_left,
        max_draws=1,
        policy_name=policy,
        trials=trials,
        seed=seed,
        hi_qualifier_rank=hi_qualifier,
        no_qualifier_rule=no_qualifier_rule,
    )
    return archie.calc_archie_equity(inp)


# ---- Hi qualifier 邏輯 ----


class TestHiQualifies:
    def test_99_plus_pair_9_qualifies(self):
        """pair of 9s + 99+ qualifier → qualify。"""
        assert archie._hi_qualifies(["9s", "9h", "Ks", "5c", "2d"], 9)

    def test_99_plus_pair_8_does_not(self):
        """pair of 8s + 99+ qualifier → 不 qualify。"""
        assert not archie._hi_qualifies(["8s", "8h", "Ks", "5c", "2d"], 9)

    def test_99_plus_pair_K_qualifies(self):
        assert archie._hi_qualifies(["Ks", "Kh", "9c", "5d", "2c"], 9)

    def test_66_plus_pair_6_qualifies(self):
        assert archie._hi_qualifies(["6s", "6h", "Ks", "5c", "2d"], 6)

    def test_66_plus_pair_5_does_not(self):
        assert not archie._hi_qualifies(["5s", "5h", "Ks", "9c", "2d"], 6)

    def test_two_pair_always_qualifies(self):
        """two pair 不論 qualifier 都 qualify。"""
        assert archie._hi_qualifies(["2s", "2h", "3c", "3d", "Ks"], 9)
        assert archie._hi_qualifies(["2s", "2h", "3c", "3d", "Ks"], 6)

    def test_trips_always_qualifies(self):
        assert archie._hi_qualifies(["2s", "2h", "2c", "Ks", "9d"], 9)

    def test_straight_qualifies(self):
        assert archie._hi_qualifies(["9c", "8d", "7s", "6h", "5c"], 9)

    def test_flush_qualifies(self):
        assert archie._hi_qualifies(["As", "Ks", "9s", "5s", "2s"], 9)

    def test_high_card_never_qualifies(self):
        assert not archie._hi_qualifies(["As", "Kh", "9c", "5d", "2c"], 9)
        assert not archie._hi_qualifies(["As", "Kh", "9c", "5d", "2c"], 6)


# ---- Split outcome 各 case ----


class TestSplitOutcomes:
    def test_double_qualify_split(self):
        """雙 qualifier：P1 hi 強（pair K 99+ qualify）+ no lo；P2 lo 強（A2346）+ no hi。

        P1 = KsKhQcJd9s (pair K qualify hi, no lo)
        P2 = As2h3d4c6s (A2346 = high card hi side、≤8 unpaired lo qualify)
        Result: split 50/50（P1 拿 hi、P2 拿 lo）

        ⚠️ 不能用 A2345 做 P2，因為 A-5 wheel 在 hi side = straight → 自動 qualify hi。
        """
        shares = archie._evaluate_archie_split(
            {"p1": ["Ks", "Kh", "Qc", "Jd", "9s"],
             "p2": ["As", "2h", "3d", "4c", "6s"]},
            hi_qualifier_rank=9,
        )
        assert shares["p1"]["equity_share"] == 0.5
        assert shares["p2"]["equity_share"] == 0.5

    def test_only_hi_qualify_takes_all(self):
        """P1 pair K（hi qualify），P2 high card no lo → P1 通吃整池。"""
        shares = archie._evaluate_archie_split(
            {"p1": ["Ks", "Kh", "Qc", "Jd", "9s"],
             "p2": ["Ah", "Kc", "Jh", "9d", "Tc"]},  # high card, no lo
            hi_qualifier_rank=9,
        )
        assert shares["p1"]["equity_share"] == 1.0
        assert shares["p2"]["equity_share"] == 0.0

    def test_only_lo_qualify_takes_all(self):
        """P1 pair 5（hi 不 qualify under 99+），P2 wheel lo → P2 通吃。

        但 P1 pair 5 也不 qualify lo（有 pair）→ P2 lo 通吃整池。
        """
        shares = archie._evaluate_archie_split(
            {"p1": ["5s", "5h", "Kc", "Qd", "Js"],  # pair 5, no qualify hi (99+)
             "p2": ["As", "2h", "3d", "4c", "5d"]},  # wheel lo
            hi_qualifier_rank=9,
        )
        assert shares["p2"]["equity_share"] == 1.0
        assert shares["p1"]["equity_share"] == 0.0

    def test_neither_qualifies_split_default(self):
        """兩家都 pair 8（99+ 不 qualify）+ 都 paired（no lo）+ 預設 split → 兩家平分。

        P1 = 8s8hKcQdJs (pair 8, kicker K) — pair 8 < 99+ qualify
        P2 = 8c8dQhJcTs (pair 8, kicker Q) — pair 8 < 99+ qualify
        → 預設 split rule → 兩家各 0.5
        """
        shares = archie._evaluate_archie_split(
            {"p1": ["8s", "8h", "Kc", "Qd", "Js"],
             "p2": ["8c", "8d", "Qh", "Jc", "Ts"]},
            hi_qualifier_rank=9,
            # no_qualifier_rule 預設 "split"
        )
        assert shares["p1"]["equity_share"] == 0.5
        assert shares["p2"]["equity_share"] == 0.5
        # 兩家 hi_share/lo_share 都是 0（沒人 qualify）
        assert shares["p1"]["hi_share"] == 0.0
        assert shares["p2"]["hi_share"] == 0.0

    def test_neither_qualifies_best_high_rule(self):
        """同 case 但明指 best-high → 最高 high hand 拿池（P1 K kicker > P2 Q kicker）。"""
        shares = archie._evaluate_archie_split(
            {"p1": ["8s", "8h", "Kc", "Qd", "Js"],
             "p2": ["8c", "8d", "Qh", "Jc", "Ts"]},
            hi_qualifier_rank=9,
            no_qualifier_rule="best-high",
        )
        assert shares["p1"]["equity_share"] == 1.0
        assert shares["p2"]["equity_share"] == 0.0

    def test_scoop_one_player(self):
        """P1 = wheel + flush（A2345 同花）→ hi (straight flush) + lo (wheel) scoop。

        雖然 A2345 同花 = straight flush，hi 強到爆；同時 5 張 ≤5 unpaired = wheel lo。
        """
        shares = archie._evaluate_archie_split(
            {"p1": ["As", "2s", "3s", "4s", "5s"],  # straight flush + wheel
             "p2": ["Kh", "Qh", "Jh", "Th", "9h"]},  # straight flush K-high (hi only)
            hi_qualifier_rank=9,
        )
        # P1 拿 lo 全（wheel）；hi 是 P2 straight flush K vs P1 straight flush wheel
        # 注意：A-2-3-4-5 同花 = wheel straight flush（最低 SF）vs K-Q-J-T-9 SF（K-high SF）
        # → P2 hi 強（K-high SF > 5-high SF）；但 P2 沒 lo
        # → split 50/50：P1 拿 lo half；P2 拿 hi half
        assert shares["p1"]["equity_share"] == 0.5
        assert shares["p2"]["equity_share"] == 0.5


# ---- Showdown ----


class TestShowdown:
    def test_lo_only_no_pair_vs_pair_K(self):
        """A2346 (lo only, hi=A-high) vs pair K → split 50/50。

        A2346 的 hi side 是 high card（A high）→ 不 qualify；
        但 P2 pair K qualify hi → P2 拿 hi half；P1 拿 lo half（A2346 ≤8 unpaired）。
        """
        r = _eq("As2h3d4c6s", "KsKhQcJd9s", draws_left=0, trials=200, hi_qualifier=9)
        assert abs(r["results"][0]["equity"] - 0.5) < 0.01
        assert abs(r["results"][1]["equity"] - 0.5) < 0.01

    def test_wheel_vs_pair_K_p1_scoops(self):
        """A2345 wheel vs pair K → A2345 hi=straight 5-high 贏 pair K，且 lo 也贏 → P1 scoop。

        驗證 wheel 在 Archie 中極強（雙 qualify monster）。
        """
        r = _eq("As2h3d4c5s", "KsKhQcJd9s", draws_left=0, trials=200, hi_qualifier=9)
        assert r["results"][0]["equity"] > 0.95

    def test_split_with_pair_AA_vs_lo_only(self):
        """P1 strong hi (pair AA) + no lo, P2 A2346 lo only no hi → split 50/50。

        ⚠️ P2 不能用 wheel（A2345 是 straight 會 qualify hi 並擊敗 P1 pair AA）。
        用 A2346 確保 P2 hi side 是 high card（不 qualify）。
        """
        r = _eq("AsAhKcQdJs", "Ac2c3d4h6d", draws_left=0, trials=200, hi_qualifier=9)
        # P1: pair AA qualify hi
        # P2: A2346 high card (no qualify hi) + ≤8 unpaired qualify lo
        # → split 50/50
        assert abs(r["results"][0]["equity"] - 0.5) < 0.05
        assert abs(r["results"][1]["equity"] - 0.5) < 0.05

    def test_calc_no_qual_split_default(self):
        """calc 層級：兩家都 pair 8（99+ 不 qualify）+ 都 paired（no lo）→ 預設 split 50/50。"""
        r = _eq(
            "8s8hKcQdJs", "8c8dQhJcTs",
            draws_left=0, trials=200, hi_qualifier=9,
        )
        assert abs(r["results"][0]["equity"] - 0.5) < 0.05
        assert abs(r["results"][1]["equity"] - 0.5) < 0.05

    def test_calc_best_high_takes_all(self):
        """明指 best-high → P1 (K kicker) 拿整池。"""
        r = _eq(
            "8s8hKcQdJs", "8c8dQhJcTs",
            draws_left=0, trials=200, hi_qualifier=9,
            no_qualifier_rule="best-high",
        )
        assert r["results"][0]["equity"] > 0.95
        assert r["results"][1]["equity"] < 0.05

    def test_no_qual_split_outcome_field(self):
        """預設 split 下，outcome 欄位 no_qual_split 接近 100%。"""
        r = _eq(
            "8s8hKcQdJs", "8c8dQhJcTs",
            draws_left=0, trials=200, hi_qualifier=9,
        )
        for player_result in r["results"]:
            assert "no_qual_split" in player_result
            assert player_result["no_qual_split"] > 0.95

    def test_99_qualifier_too_high_p1_lo_takes(self):
        """P1 pair 8（99+ 不 qualify hi）+ no lo, P2 A2346 lo only → P2 通吃。

        ⚠️ 用 A2346 而非 wheel：wheel 是 straight 會 qualify hi（已 qualify 不論 99+ 或 66+）。
        """
        r = _eq("8s8hKcQdJs", "Ah2c3d4d6h", draws_left=0, trials=200, hi_qualifier=9)
        # P1 pair 8 不 qualify hi（99+）, no lo（paired hi）
        # P2 A2346 不 qualify hi（high card）, qualify lo
        # → 沒人 qualify hi → 走 fallback：最高 high hand
        # P1 pair 8 vs P2 A-high → P1 win hi 那一半
        # 但 P2 lo qualify → lo 整池給 P2... 我的邏輯：lo qualify only 拿整池
        # 所以 P2 拿 lo half, P1 拿 fallback hi half → split 50/50
        # 但實際我寫的 Case C 是「lo qualify only → lo 通吃整池」，所以 P2 拿全
        # ↑ 重新檢查邏輯
        # 結論：P2 win > 0.95（lo only takes all）
        assert r["results"][1]["equity"] > 0.95

    def test_66_qualifier_p1_pair_8_qualify(self):
        """同 case 但 66+ → P1 pair 8 qualify hi → split 50/50。"""
        # 用 A2346 確保 P2 純粹 lo qualify（不會像 wheel 自動 hi qualify）
        r = _eq("8s8hKcQdJs", "Ah2c3d4d6h", draws_left=0, trials=200, hi_qualifier=6)
        # P1 hi qualify (pair 8 ≥ 6) + P2 lo qualify → split 50/50
        assert abs(r["results"][0]["equity"] - 0.5) < 0.05
        assert abs(r["results"][1]["equity"] - 0.5) < 0.05


# ---- Heuristic policy ----


class TestPolicies:
    def test_basic_pats_always(self):
        p = archie.ArchieBasicPolicy()
        assert p.decide(["As", "2h", "3d", "4c", "5s"], 1) == []
        assert p.decide(["As", "Kh", "9c", "5d", "2c"], 1) == []

    def test_heuristic_pats_dual(self):
        """A2345 同花 = straight flush + wheel → pat。"""
        p = archie.ArchieHeuristicPolicy()
        assert p.decide(["As", "2s", "3s", "4s", "5s"], 1) == []

    def test_heuristic_pats_made_lo(self):
        """A2345 = wheel lo → pat（即使 hi 是 straight）。"""
        p = archie.ArchieHeuristicPolicy()
        assert p.decide(["As", "2h", "3d", "4c", "5s"], 1) == []

    def test_heuristic_pats_strong_hi(self):
        """Quads → pat。"""
        p = archie.ArchieHeuristicPolicy()
        assert p.decide(["As", "Ah", "Ad", "Ac", "Kc"], 1) == []

    def test_heuristic_4card_to_lo(self):
        """A234 + K → 換 K 攻 lo。"""
        p = archie.ArchieHeuristicPolicy()
        result = p.decide(["As", "2h", "3d", "4c", "Kh"], 1)
        # 換 Kh（index 4）
        assert result == [4]


# ---- Reproducibility / Validation ----


class TestReproducibility:
    def test_same_seed(self):
        r1 = _eq("As2h3d4c5s", "KsKhQcJd9s", draws_left=1, trials=300, seed=99)
        r2 = _eq("As2h3d4c5s", "KsKhQcJd9s", draws_left=1, trials=300, seed=99)
        assert r1["results"][0]["equity"] == r2["results"][0]["equity"]


class TestValidation:
    def test_wrong_count(self):
        with pytest.raises(WrongCardCountError):
            archie.parse_archie_input(
                p_hands={"p1": "AsKs", "p2": "xxxxxxxxxx"},
                draws_left=1,
            )

    def test_only_one_player(self):
        with pytest.raises(MissingPlayerError):
            archie.parse_archie_input(
                p_hands={"p1": "AsKsQsJsTs"},
                draws_left=1,
            )

    def test_invalid_qualifier(self):
        with pytest.raises(ValueError):
            archie.parse_archie_input(
                p_hands={"p1": "AsKsQsJsTs", "p2": "xxxxxxxxxx"},
                draws_left=1,
                hi_qualifier_rank=5,  # invalid
            )

    def test_invalid_no_qualifier_rule(self):
        with pytest.raises(ValueError):
            archie.parse_archie_input(
                p_hands={"p1": "AsKsQsJsTs", "p2": "xxxxxxxxxx"},
                draws_left=1,
                no_qualifier_rule="invalid",  # invalid
            )


# ---- Result structure ----


class TestResultStructure:
    def test_has_required_fields(self):
        """預設 hi_qualifier=66+ + no_qualifier_rule=split（亞洲規則常用）。"""
        r = _eq("As2h3d4c5s", "KsKhQcJd9s", draws_left=0, trials=100)
        assert r["game"] == "archie"
        assert "hi_qualifier" in r
        assert r["hi_qualifier"] == "66+"
        assert "no_qualifier_rule" in r
        assert r["no_qualifier_rule"] == "split"
        assert "results" in r
        first = r["results"][0]
        assert "equity" in first
        assert "hi_win_rate" in first
        assert "lo_win_rate" in first
        assert "scoop" in first
        assert "no_qual_split" in first  # 新 outcome 欄位

    def test_99_qualifier_explicit(self):
        """明指 99+ 時 result 顯示 99+。"""
        r = _eq("As2h3d4c5s", "KsKhQcJd9s", draws_left=0, trials=50, hi_qualifier=9)
        assert r["hi_qualifier"] == "99+"

    def test_best_high_rule_explicit(self):
        """明指 best-high 時 result 顯示 best-high。"""
        r = _eq("As2h3d4c5s", "KsKhQcJd9s", draws_left=0, trials=50,
                no_qualifier_rule="best-high")
        assert r["no_qualifier_rule"] == "best-high"
