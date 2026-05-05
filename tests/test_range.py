"""Hand Range parser 測試。"""

import pytest

from poker_equity.core.range import looks_like_range, parse_range


class TestSinglePair:
    def test_aa(self):
        combos = parse_range("AA")
        assert len(combos) == 6
        assert ("As", "Ah") in combos or ("Ah", "As") in combos

    def test_22(self):
        combos = parse_range("22")
        assert len(combos) == 6


class TestSuitedOffsuit:
    def test_aks(self):
        """AKs = 4 同花 combos。"""
        combos = parse_range("AKs")
        assert len(combos) == 4
        # 每個 combo 兩張同花
        for c1, c2 in combos:
            assert c1[1] == c2[1]
            assert c1[0] == "A"
            assert c2[0] == "K"

    def test_ako(self):
        """AKo = 12 不同花 combos。"""
        combos = parse_range("AKo")
        assert len(combos) == 12
        for c1, c2 in combos:
            assert c1[1] != c2[1]

    def test_ak_no_suffix(self):
        """AK = AKs + AKo = 16 combos。"""
        combos = parse_range("AK")
        assert len(combos) == 16


class TestSpecificCombo:
    def test_asks(self):
        """AsKs = 1 specific combo。"""
        combos = parse_range("AsKs")
        assert len(combos) == 1
        assert ("As", "Ks") in combos


class TestPlus:
    def test_jj_plus(self):
        """JJ+ = JJ + QQ + KK + AA = 24 combos。"""
        combos = parse_range("JJ+")
        assert len(combos) == 24

    def test_aa_plus(self):
        """AA+ = 只有 AA。"""
        combos = parse_range("AA+")
        assert len(combos) == 6

    def test_ajs_plus(self):
        """AJs+ = AJs, AQs, AKs = 12 combos。"""
        combos = parse_range("AJs+")
        assert len(combos) == 12  # 3 hands × 4 suits each

    def test_k8s_plus(self):
        """K8s+ = K8s, K9s, KTs, KJs, KQs = 20 combos。"""
        combos = parse_range("K8s+")
        assert len(combos) == 20  # 5 × 4

    def test_aj_plus_no_suit(self):
        """AJ+ = AJs+ + AJo+ = AJ + AQ + AK = 48 combos。"""
        combos = parse_range("AJ+")
        assert len(combos) == 3 * 16  # 3 hands × 16 each


class TestDashPair:
    def test_jj_to_99(self):
        """JJ-99 = JJ + TT + 99 = 18 combos。"""
        combos = parse_range("JJ-99")
        assert len(combos) == 18

    def test_aa_to_qq(self):
        combos = parse_range("AA-QQ")
        assert len(combos) == 18


class TestDashConnector:
    def test_jts_to_87s(self):
        """JTs-87s（同 gap=1）= JTs + T9s + 98s + 87s = 16 combos。"""
        combos = parse_range("JTs-87s")
        assert len(combos) == 16

    def test_kqs_to_k9s(self):
        """KQs-K9s（同 high K）= KQs + KJs + KTs + K9s = 16 combos。"""
        combos = parse_range("KQs-K9s")
        assert len(combos) == 16


class TestComma:
    def test_multiple_ranges(self):
        """AA, KK, AKs = 6 + 6 + 4 = 16 combos。"""
        combos = parse_range("AA, KK, AKs")
        assert len(combos) == 16

    def test_dedup(self):
        """重複 range 應該去重。"""
        combos1 = parse_range("AA")
        combos2 = parse_range("AA, AA")
        assert len(combos1) == len(combos2)


class TestRandom:
    def test_random_keyword(self):
        """random / any = 1326 combos。"""
        combos = parse_range("random")
        assert len(combos) == 1326

    def test_any_keyword(self):
        combos = parse_range("any")
        assert len(combos) == 1326


class TestComplexRanges:
    def test_premium_range(self):
        """常見 premium opening range。"""
        # QQ+, AKs, AKo = 18 + 4 + 12 = 34 combos
        combos = parse_range("QQ+, AKs, AKo")
        assert len(combos) == 34

    def test_full_top_range(self):
        """頂級 range。"""
        # JJ+, AJs+, KQs, AJo+ = 24 + 12 + 4 + 36 = 76
        combos = parse_range("JJ+, AJs+, KQs, AJo+")
        # AJs+ = AJs, AQs, AKs (3 × 4 = 12)
        # AJo+ = AJo, AQo, AKo (3 × 12 = 36)
        # JJ+ = JJ, QQ, KK, AA (4 × 6 = 24)
        # KQs = 4
        assert len(combos) == 24 + 12 + 4 + 36


class TestErrors:
    def test_invalid_rank(self):
        with pytest.raises(ValueError):
            parse_range("XX")

    def test_pair_with_suit(self):
        with pytest.raises(ValueError):
            parse_range("AAs")

    def test_invalid_suit_marker(self):
        with pytest.raises(ValueError):
            parse_range("AKx")


class TestLooksLikeRange:
    def test_specific_card(self):
        assert not looks_like_range("As")  # 單張 card

    def test_specific_combo(self):
        assert not looks_like_range("AsKs")  # 具體 combo

    def test_pair(self):
        assert looks_like_range("AA")

    def test_suited(self):
        assert looks_like_range("AKs")

    def test_plus(self):
        assert looks_like_range("JJ+")

    def test_dash(self):
        assert looks_like_range("JJ-99")

    def test_comma(self):
        assert looks_like_range("AA, KK")

    def test_random(self):
        assert looks_like_range("random")
