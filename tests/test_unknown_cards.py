"""未知牌（?? / xx）功能測試。"""

import pytest

from poker_equity.core.card import (
    StudHand,
    make_stud_hand,
    parse_hand_with_unknowns,
    parse_stud_hand,
)
from poker_equity.exceptions import WrongCardCountError
from poker_equity.games import draw_27, holdem, omaha, stud


class TestUnknownParser:
    def test_parse_question_marks(self):
        """?? 表示 1 張未知。"""
        cards, unk = parse_hand_with_unknowns("??")
        assert cards == []
        assert unk == 1

    def test_parse_xx(self):
        """xx 也表示 1 張未知（避 shell wildcard）。"""
        cards, unk = parse_hand_with_unknowns("xx")
        assert cards == []
        assert unk == 1

    def test_mixed(self):
        """已知 + 未知混合。"""
        cards, unk = parse_hand_with_unknowns("Asxx")
        assert cards == ["As"]
        assert unk == 1

    def test_two_unknowns(self):
        """xxxx = 2 張未知。"""
        cards, unk = parse_hand_with_unknowns("xxxx")
        assert cards == []
        assert unk == 2

    def test_five_unknowns(self):
        """xxxxxxxxxx = 5 張未知（Draw 用）。"""
        cards, unk = parse_hand_with_unknowns("xxxxxxxxxx")
        assert cards == []
        assert unk == 5


class TestStudHandUnknowns:
    def test_parse_stud_with_unknown_down(self):
        """(??)Qc = 暗牌未知 + 明牌 Qc。"""
        sh = parse_stud_hand("(??)Qc")
        assert sh.down == []
        assert sh.unknown_down == 1
        assert sh.up == ["Qc"]

    def test_parse_stud_with_xx(self):
        sh = parse_stud_hand("(xx)9d")
        assert sh.unknown_down == 1
        assert sh.up == ["9d"]

    def test_make_stud_explicit_unknown(self):
        sh = make_stud_hand("xx", "Qc")
        assert sh.unknown_down == 1
        assert sh.up == ["Qc"]
        assert sh.total == 2

    def test_str_includes_unknowns(self):
        sh = StudHand(down=["As"], up=["Qc"], unknown_down=1, unknown_up=0)
        assert str(sh) == "(As??)Qc"


class TestHoldemUnknown:
    def test_aks_vs_random_known_baseline(self):
        """AKs vs random preflop ≈ 67%（標準 PokerStove 數字）。"""
        inp = holdem.parse_holdem_input(
            p_hands={"p1": "AsKs", "p2": "xxxx"},
            trials=10_000,
            seed=42,
        )
        r = holdem.calc_equity(inp)
        p1_win = r["results"][0]["win"]
        assert 0.62 <= p1_win <= 0.72, f"AKs vs random p1.win={p1_win}"

    def test_aa_vs_random_known_baseline(self):
        """AA vs random ≈ 85%。"""
        inp = holdem.parse_holdem_input(
            p_hands={"p1": "AsAd", "p2": "xxxx"},
            trials=10_000,
            seed=42,
        )
        r = holdem.calc_equity(inp)
        p1_win = r["results"][0]["win"]
        assert 0.82 <= p1_win <= 0.88, f"AA vs random p1.win={p1_win}"

    def test_unknown_count_in_result(self):
        """JSON 結果含 unknown_cards 欄位。"""
        inp = holdem.parse_holdem_input(
            p_hands={"p1": "AsKs", "p2": "xxxx"},
            trials=500,
        )
        r = holdem.calc_equity(inp)
        assert r["results"][0]["unknown_cards"] == 0
        assert r["results"][1]["unknown_cards"] == 2


class TestOmahaUnknown:
    def test_aakk_ds_vs_random(self):
        """AAKKds vs random PLO ≈ 70%。"""
        inp = omaha.parse_omaha_input(
            p_hands={"p1": "AsAhKsKh", "p2": "xxxxxxxx"},
            trials=5_000,
            seed=42,
        )
        r = omaha.calc_plo_equity(inp)
        p1_win = r["results"][0]["win"]
        assert 0.65 <= p1_win <= 0.75, f"AAKKds vs random p1.win={p1_win}"

    def test_lo8_aa23_vs_random(self):
        """AA23 PLO8 vs random ≈ 70%+ equity。"""
        inp = omaha.parse_omaha_input(
            p_hands={"p1": "AsAh2s3h", "p2": "xxxxxxxx"},
            trials=3_000,
            seed=42,
        )
        r = omaha.calc_lo8_equity(inp)
        p1_eq = r["results"][0]["equity"]
        assert p1_eq > 0.65, f"AA23 vs random equity={p1_eq}"


class TestStudUnknown:
    def test_aa_vs_unknown_third_street(self):
        """AA + K vs (??)9 → AA 大幅領先。"""
        inp = stud.parse_stud_input(
            shorthand={"p1": "(AsAd)Kc", "p2": "(xx)9h"},
            trials=2_000,
            seed=42,
        )
        r = stud.calc_stud_equity(inp)
        p1_win = r["results"][0]["win"]
        assert p1_win > 0.65, f"AA vs random stud p1.win={p1_win}"

    def test_razz_a23_vs_unknown(self):
        """A23 vs (??)9 in Razz → A23 領先。"""
        inp = stud.parse_stud_input(
            shorthand={"p1": "(2c3d)Ah", "p2": "(xx)9d"},
            trials=2_000,
            seed=42,
        )
        r = stud.calc_razz_equity(inp)
        p1_win = r["results"][0]["win"]
        assert p1_win > 0.6, f"A23 vs random razz p1.win={p1_win}"


class TestDrawUnknown:
    def test_pat_number_one_vs_random(self):
        """Pat Number One vs random 5-card ≈ 98%+。"""
        inp = draw_27.parse_draw_input(
            p_hands={"p1": "2c3d4s5h7c", "p2": "xxxxxxxxxx"},
            draws_left=3,
            max_draws=3,
            policy_name="heuristic",
            trials=1_500,
            seed=42,
        )
        r = draw_27.calc_27_draw_equity(inp, "27td")
        p1_win = r["results"][0]["win"]
        assert p1_win > 0.95, f"Number One vs random p1.win={p1_win}"

    def test_unknown_cards_in_result(self):
        inp = draw_27.parse_draw_input(
            p_hands={"p1": "2c3d4s5h7c", "p2": "xxxxxxxxxx"},
            draws_left=0,
            max_draws=3,
            trials=500,
        )
        r = draw_27.calc_27_draw_equity(inp, "27td")
        assert r["results"][1]["unknown_cards"] == 5


class TestValidationErrors:
    def test_holdem_wrong_count_with_unknowns(self):
        """Hold'em 必為 2 張（含未知）。"""
        with pytest.raises(WrongCardCountError):
            holdem.parse_holdem_input(p_hands={"p1": "Asxx", "p2": "xxxxxx"})  # P2 = 3 張

    def test_omaha_wrong_count(self):
        """Omaha 必為 4 張。"""
        with pytest.raises(WrongCardCountError):
            omaha.parse_omaha_input(p_hands={"p1": "AsKs", "p2": "xxxxxxxx"})  # P1 = 2 張
