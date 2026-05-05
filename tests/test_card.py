"""測試 Card 解析（core/card.py）。"""

import pytest

from poker_equity.core.card import (
    StudHand,
    make_stud_hand,
    parse_card,
    parse_hand,
    parse_stud_hand,
    validate_card_count,
    validate_no_duplicates,
)
from poker_equity.exceptions import (
    DuplicateCardError,
    InvalidCardError,
    WrongCardCountError,
)


class TestParseCard:
    def test_basic(self):
        assert parse_card("As") == "As"
        assert parse_card("Tc") == "Tc"
        assert parse_card("2h") == "2h"

    def test_normalize_case(self):
        assert parse_card("ah") == "Ah"
        assert parse_card("AS") == "As"
        assert parse_card("aS") == "As"

    def test_invalid_length(self):
        with pytest.raises(InvalidCardError):
            parse_card("A")
        with pytest.raises(InvalidCardError):
            parse_card("AsK")
        with pytest.raises(InvalidCardError):
            parse_card("")

    def test_invalid_rank(self):
        with pytest.raises(InvalidCardError):
            parse_card("1s")  # 1 is not a valid rank
        with pytest.raises(InvalidCardError):
            parse_card("Bs")

    def test_invalid_suit(self):
        with pytest.raises(InvalidCardError):
            parse_card("Ax")
        with pytest.raises(InvalidCardError):
            parse_card("AS ")  # 因為 'AS '長度 3 → 先觸發長度錯誤


class TestParseHand:
    def test_two_cards(self):
        assert parse_hand("AsKs") == ["As", "Ks"]

    def test_five_cards(self):
        assert parse_hand("AcKcQcJcTc") == ["Ac", "Kc", "Qc", "Jc", "Tc"]

    def test_empty(self):
        assert parse_hand("") == []

    def test_odd_length(self):
        with pytest.raises(InvalidCardError):
            parse_hand("AsK")


class TestStudHand:
    def test_parse_basic(self):
        sh = parse_stud_hand("(AsKs)Qc")
        assert sh.down == ["As", "Ks"]
        assert sh.up == ["Qc"]
        assert sh.total == 3

    def test_parse_only_up(self):
        sh = parse_stud_hand("()QcJh4d")
        assert sh.down == []
        assert sh.up == ["Qc", "Jh", "4d"]

    def test_parse_only_down(self):
        sh = parse_stud_hand("(AsKsQc)")
        assert sh.down == ["As", "Ks", "Qc"]
        assert sh.up == []

    def test_make_from_explicit(self):
        sh = make_stud_hand("AsKs", "QcJh")
        assert sh.down == ["As", "Ks"]
        assert sh.up == ["Qc", "Jh"]
        assert sh.total == 4

    def test_str_representation(self):
        sh = StudHand(down=["As", "Ks"], up=["Qc"])
        assert str(sh) == "(AsKs)Qc"

    def test_invalid_format(self):
        with pytest.raises(InvalidCardError):
            parse_stud_hand("AsKsQc")  # 沒括號
        with pytest.raises(InvalidCardError):
            parse_stud_hand("(AsKs Qc)")  # 含空格


class TestValidateNoDuplicates:
    def test_ok(self):
        validate_no_duplicates(["As", "Kd", "Qc"])  # 不應 raise

    def test_dup(self):
        with pytest.raises(DuplicateCardError):
            validate_no_duplicates(["As", "As"])

    def test_cross_player_dup(self):
        # 兩玩家拿同張
        with pytest.raises(DuplicateCardError):
            validate_no_duplicates(["As", "Ks", "As", "Qd"])


class TestValidateCardCount:
    def test_ok(self):
        validate_card_count(["As", "Ks"], 2)

    def test_wrong(self):
        with pytest.raises(WrongCardCountError):
            validate_card_count(["As"], 2)
        with pytest.raises(WrongCardCountError):
            validate_card_count(["As", "Ks", "Qd"], 2)
