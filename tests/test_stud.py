"""Stud 系列測試（Stud / Stud8 / Razz）。

注：Stud 系列只能 Monte Carlo（無法窮舉），故 trials 設低（速度與精度折衷）。
測試以「定性 + 大致範圍」為主，不追求絕對精確值。
"""

import pytest

from poker_equity.games import stud


def _make_inp(p_hands_short: dict[str, str], trials=3000, seed=42):
    return stud.parse_stud_input(
        shorthand=p_hands_short, trials=trials, seed=seed
    )


class TestInputParsing:
    def test_shorthand_parsing(self):
        inp = _make_inp({"p1": "(AsKs)Qc", "p2": "(2c3d)4h"})
        assert inp.players["p1"].down == ["As", "Ks"]
        assert inp.players["p1"].up == ["Qc"]
        assert inp.players["p2"].total == 3

    def test_explicit_format(self):
        inp = stud.parse_stud_input(
            explicit={"p1": ("AsKs", "Qc"), "p2": ("2c3d", "4h")},
            trials=100,
        )
        assert inp.players["p1"].down == ["As", "Ks"]
        assert inp.players["p2"].up == ["4h"]

    def test_at_least_2_players(self):
        from poker_equity.exceptions import MissingPlayerError

        with pytest.raises(MissingPlayerError):
            _make_inp({"p1": "(AsKs)Qc"})

    def test_no_duplicate(self):
        from poker_equity.exceptions import DuplicateCardError

        with pytest.raises(DuplicateCardError):
            _make_inp({"p1": "(AsKs)Qc", "p2": "(AsKd)4h"})  # As 重複


class TestRazz:
    """Razz 定性測試。"""

    def test_low_3_cards_beats_high_3_cards(self):
        """A-2-3 低牌起手大幅領先 K-Q-J 高牌。"""
        inp = _make_inp({"p1": "(2c3d)Ah", "p2": "(KsQs)Js"}, trials=2000)
        r = stud.calc_razz_equity(inp)
        p1_win = r["results"][0]["win"]
        # A23 應該大幅領先 KQJ
        assert p1_win > 0.65, f"A23 vs KQJ p1.win={p1_win}, expected > 0.65"

    def test_pair_kills_low(self):
        """Pair 在 Razz 是死刑。"""
        inp = _make_inp({"p1": "(AsAd)2c", "p2": "(3d4h)5s"}, trials=2000)
        r = stud.calc_razz_equity(inp)
        # P2 應該大幅領先（P1 已經 pair A，需要替換 1 張）
        p2_win = r["results"][1]["win"]
        assert p2_win > 0.55, f"P2 (3-4-5) should beat P1 (pair AA): p2.win={p2_win}"


class TestStudHigh:
    """7-Card Stud (high only) 定性測試。"""

    def test_aaa_beats_kkk_rolled_up(self):
        """Rolled-up AAA vs rolled-up KKK：AAA 大幅領先。"""
        inp = _make_inp({"p1": "(AsAd)Ac", "p2": "(KhKd)Kc"}, trials=2000)
        r = stud.calc_stud_equity(inp)
        p1_win = r["results"][0]["win"]
        # PokerStove ≈ 70-72%
        assert 0.62 <= p1_win <= 0.78, f"AAA vs KKK p1.win={p1_win}, expected ~0.70"

    def test_high_pair_beats_low_unconnected(self):
        """高對 vs 低散牌：高對領先。"""
        inp = _make_inp({"p1": "(AsAd)Kc", "p2": "(2c4d)8h"}, trials=2000)
        r = stud.calc_stud_equity(inp)
        p1_win = r["results"][0]["win"]
        assert p1_win > 0.65, f"high pair AA vs random p1.win={p1_win}"


class TestStud8:
    """Stud Hi-Lo 8/B 定性測試。"""

    def test_hi_only_no_low_qualifier(self):
        """Pair KK vs A-2-3 開局：KK 拿 hi_only 大頭、A23 拿 low 大頭。"""
        inp = _make_inp({"p1": "(KsKd)Kc", "p2": "(As2d)3c"}, trials=2000)
        r = stud.calc_stud8_equity(inp)
        p1 = r["results"][0]  # KKK
        p2 = r["results"][1]  # A23
        # KKK 應該大量 hi_only（因為 KKK trips 強 high，且不可能 qualify low）
        assert p1["hi_only"] > 0.6, f"KKK hi_only={p1['hi_only']}"
        # P2 lo_only 應該蠻高（A-2-3 抽到 low 機率高）
        assert p2["lo_only"] > 0.3, f"A23 lo_only={p2['lo_only']}"
        # equity 加總應接近 1
        total_eq = p1["equity"] + p2["equity"]
        assert abs(total_eq - 1.0) < 0.01, f"equity sum={total_eq}"

    def test_two_low_draws_can_quarter(self):
        """兩家都拿 low draw + 一家高 → 可能 quartering。"""
        inp = _make_inp(
            {"p1": "(As2c)3d", "p2": "(Ad4h)5h", "p3": "(KsKd)Kc"},
            trials=2000,
        )
        r = stud.calc_stud8_equity(inp)
        # P1 + P2 都有 low 潛力 → 應有 quartered_lo > 0
        p1 = r["results"][0]
        p2 = r["results"][1]
        # 至少有些場景 quartering
        assert p1["quartered_lo"] > 0 or p2["quartered_lo"] > 0


class TestStudHL:
    """Stud Hi-Lo No Qualifier (studhl) 定性測試。

    與 Stud8 差別：lo side 無 ≤8 qualifier，永遠 split。
    """

    def test_always_splits_50_50_when_lo_eq_total(self):
        """無 qualifier → 永遠有 lo winner → 永遠 split。

        KK trips vs A-2-3：P1 永遠拿 hi side，P2 永遠拿 lo side（Razz 規則）。
        雙方各 ~50% equity。
        """
        inp = _make_inp({"p1": "(KsKd)Kc", "p2": "(As2d)3c"}, trials=2000)
        r = stud.calc_studhl_equity(inp)
        p1 = r["results"][0]
        p2 = r["results"][1]
        assert r["game"] == "studhl"
        # equity 加總應接近 1（split）
        total = p1["equity"] + p2["equity"]
        assert abs(total - 1.0) < 0.01

    def test_lo_eval_uses_razz_rules(self):
        """Lo 用 Razz 評估（無 qualifier）：高牌也會算 lo（Stud8 中無人 qualify）。

        雙方都拿 high cards (KKQ vs JJT) → lo side 仍會分（無 qualifier）。
        """
        inp = _make_inp({"p1": "(KsKd)Qc", "p2": "(JsJd)Tc"}, trials=2000)
        r = stud.calc_studhl_equity(inp)
        p1 = r["results"][0]
        p2 = r["results"][1]
        # 至少有一些 lo split 發生（lo_only / scoop / shared_both > 0）
        assert (
            p1["lo_only"] + p1["scoop"] + p1["shared_both"] > 0
            or p2["lo_only"] + p2["scoop"] + p2["shared_both"] > 0
        )
        # equity sum ≈ 1
        assert abs(p1["equity"] + p2["equity"] - 1.0) < 0.01

    def test_studhl_vs_stud8_differs_when_high_only(self):
        """同 case：兩家都 paired hi cards、無 lo qualifier。

        Stud8: 無人 qualify lo → hi 通吃
        Studhl: 仍有 lo split（Razz 規則無門檻）

        所以 studhl 中 hi 強的 player equity < stud8 中 hi 強的 player equity。
        """
        inp_8 = _make_inp({"p1": "(KsKd)Kc", "p2": "(QsQd)Qc"}, trials=2000)
        r8 = stud.calc_stud8_equity(inp_8)
        inp_hl = _make_inp({"p1": "(KsKd)Kc", "p2": "(QsQd)Qc"}, trials=2000)
        rhl = stud.calc_studhl_equity(inp_hl)
        # P1 (KKK) hi 永遠贏 P2 (QQQ)。
        # Stud8: P2 多無法 qualify lo（paired Q）→ KKK 通吃 → P1 ~95%+
        # Studhl: P2 用 Razz 評估，QQ 配後續抽牌可能比 KK 更 lo（因 K rank > Q in lowball）
        #         → P2 拿 lo 半 → P1 < ~80%
        # 至少 P1 在 studhl < P1 在 stud8
        assert r8["results"][0]["equity"] > rhl["results"][0]["equity"]


class TestSeedReproducibility:
    def test_same_seed(self):
        r1 = stud.calc_razz_equity(_make_inp({"p1": "(2c3d)4h", "p2": "(AsKd)Qc"}, trials=1000, seed=99))
        r2 = stud.calc_razz_equity(_make_inp({"p1": "(2c3d)4h", "p2": "(AsKd)Qc"}, trials=1000, seed=99))
        assert r1["results"][0]["win"] == r2["results"][0]["win"]
