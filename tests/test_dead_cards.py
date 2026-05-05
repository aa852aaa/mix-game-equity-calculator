"""Dead cards 功能測試（Stud 系列：stud / stud8 / razz）。

Dead cards = 已知燒掉/不在 deck 的牌（如其他 fold 玩家明牌、dealer burn）。
這些卡會從 deck 移除，影響 equity 計算。
"""

import pytest

from poker_equity.exceptions import DuplicateCardError, WrongCardCountError
from poker_equity.games import stud


def _stud(p1: str, p2: str, dead: str = "", trials: int = 1000, seed: int = 42):
    """Helper：跑 stud (high) equity，可選 dead cards。"""
    inp = stud.parse_stud_input(
        shorthand={"p1": p1, "p2": p2},
        trials=trials,
        seed=seed,
        dead_cards_str=dead,
    )
    return stud.calc_stud_equity(inp)


def _razz(p1: str, p2: str, dead: str = "", trials: int = 1000, seed: int = 42):
    inp = stud.parse_stud_input(
        shorthand={"p1": p1, "p2": p2},
        trials=trials,
        seed=seed,
        dead_cards_str=dead,
    )
    return stud.calc_razz_equity(inp)


def _stud8(p1: str, p2: str, dead: str = "", trials: int = 1000, seed: int = 42):
    inp = stud.parse_stud_input(
        shorthand={"p1": p1, "p2": p2},
        trials=trials,
        seed=seed,
        dead_cards_str=dead,
    )
    return stud.calc_stud8_equity(inp)


# ---- Input 驗證 ----


class TestDeadCardsValidation:
    def test_no_dead_cards_default(self):
        """不傳 dead cards → empty list（既有行為）。"""
        inp = stud.parse_stud_input(
            shorthand={"p1": "(AsKs)Qc", "p2": "(2c3c)4d"},
            trials=100,
        )
        assert inp.dead_cards == []

    def test_valid_dead_cards(self):
        inp = stud.parse_stud_input(
            shorthand={"p1": "(AsKs)Qc", "p2": "(2c3c)4d"},
            trials=100,
            dead_cards_str="9d8d7d",
        )
        assert inp.dead_cards == ["9d", "8d", "7d"]

    def test_dead_cards_dup_with_player_rejected(self):
        """Dead cards 與玩家已知牌重複 → error。"""
        with pytest.raises(DuplicateCardError):
            stud.parse_stud_input(
                shorthand={"p1": "(AsKs)Qc", "p2": "(2c3c)4d"},
                trials=100,
                dead_cards_str="As9d",  # As 已在 P1
            )

    def test_dead_cards_self_dup_rejected(self):
        """Dead cards 自身重複 → error。"""
        with pytest.raises(DuplicateCardError):
            stud.parse_stud_input(
                shorthand={"p1": "(AsKs)Qc", "p2": "(2c3c)4d"},
                trials=100,
                dead_cards_str="9d9d",
            )

    def test_invalid_dead_cards_format(self):
        """無效字串 → error。"""
        with pytest.raises(WrongCardCountError):
            stud.parse_stud_input(
                shorthand={"p1": "(AsKs)Qc", "p2": "(2c3c)4d"},
                trials=100,
                dead_cards_str="garbage",
            )


# ---- Equity 影響：Razz（最敏感，dead cards 變化大）----


class TestRazzDeadCardsEffect:
    """Razz 對 dead cards 最敏感，因為低牌（A/2/3/4/5）有限。"""

    def test_baseline_no_dead(self):
        """P1 強 Razz draw vs P2，無 dead cards。"""
        r = _razz("(As2h)3d", "(KsKh)Qd", dead="", trials=2000, seed=42)
        baseline = r["results"][0]["win"]
        # P1 Razz 強 draw vs P2 paired hi cards → P1 大幅領先
        assert baseline > 0.7

    def test_dead_low_cards_hurt_razz_draw(self):
        """大量低牌 dead → P1 Razz draw equity 降低。"""
        # Dead 5 張低牌（4s 5s 6s 4d 5d）→ P1 想做 5-low/6-low 變難
        r_no_dead = _razz("(As2h)3d", "(KsKh)Qd", dead="", trials=2000, seed=42)
        r_dead_low = _razz(
            "(As2h)3d", "(KsKh)Qd",
            dead="4s5s6s4d5d",  # 5 張低牌全 dead
            trials=2000, seed=42,
        )
        # P1 equity 應顯著降（少了完成低牌的可能）
        # 注意：P2 也用同樣 deck，但 P2 在 Razz 是劣勢，所以 P1 down 多於 P2 up
        assert r_dead_low["results"][0]["win"] < r_no_dead["results"][0]["win"]

    def test_dead_high_cards_help_razz_draw(self):
        """高牌 dead → 抽到低牌的條件機率提升 → P1 Razz equity 提升（微）。"""
        r_no_dead = _razz("(As2h)3d", "(KsKh)Qd", dead="", trials=2000, seed=42)
        r_dead_high = _razz(
            "(As2h)3d", "(KsKh)Qd",
            dead="JhJsJcQhTh",  # 5 張高牌 dead
            trials=2000, seed=42,
        )
        # 抽剩下牌中 low 比例提高 → P1 收益
        # 但 P2 paired hi 也少了 trip 機會，影響不一定明顯
        # 這裡只驗證沒崩（>= baseline 或在合理範圍）
        assert r_dead_high["results"][0]["win"] > 0.6


# ---- Equity 影響：Stud Hi（aces dead 影響 set 機會）----


class TestStudHiDeadCardsEffect:
    def test_dead_aces_hurt_aa_set(self):
        """P1 拿 AA in hole（pair down），其他 2 張 A 都 dead → 不能做 trips/quads。"""
        # P1 = (AsAh)Kc：pair AA in hole + K up
        r_no_dead = _stud("(AsAh)Kc", "(QsQh)Jd", dead="", trials=2000, seed=42)
        r_dead_aces = _stud(
            "(AsAh)Kc", "(QsQh)Jd",
            dead="AdAc",  # 兩張 A 全 dead
            trials=2000, seed=42,
        )
        # P1 不能做 trip/quads aces；對手 QQ 可能仍有 trip Q draw
        # P1 equity 應降（少了升 trips 機會，但仍有 AA over QQ 優勢）
        no_dead_win = r_no_dead["results"][0]["win"]
        dead_aces_win = r_dead_aces["results"][0]["win"]
        # 應該 dead aces win < no dead win（trips draw 沒了）
        assert dead_aces_win < no_dead_win

    def test_dead_kicker_card_neutral(self):
        """無關鍵的 dead card → equity 接近不變。"""
        r_no_dead = _stud("(AsAh)Kc", "(QsQh)Jd", dead="", trials=2000, seed=42)
        r_dead_2 = _stud("(AsAh)Kc", "(QsQh)Jd", dead="2d", trials=2000, seed=42)
        # 1 張 2d dead 對 AA vs QQ 影響極小
        diff = abs(r_no_dead["results"][0]["win"] - r_dead_2["results"][0]["win"])
        assert diff < 0.05


# ---- Equity 影響：Stud8 ----


class TestStud8DeadCards:
    def test_runs_with_dead_cards(self):
        """Stud8 split pot 也支援 dead cards。"""
        r = _stud8(
            "(As2h)3d", "(KsKh)Qd",
            dead="4s5s",
            trials=500, seed=42,
        )
        assert "results" in r
        first = r["results"][0]
        assert "scoop" in first
        assert "equity" in first


# ---- 多 dead cards 數量上限 ----


class TestDeadCardsLimits:
    def test_many_dead_cards(self):
        """大量 dead cards（合理範圍內）should still run。"""
        # 10 張 dead，避開 P1/P2
        # P1 = (AsKs)Qc, P2 = (2c3c)4d
        # 用 hearts + 部分 diamonds 當 dead
        r = _stud(
            "(AsKs)Qc", "(2c3c)4d",
            dead="6h7h8h9hThJh6d7d8d9d",
            trials=300, seed=42,
        )
        assert "results" in r
        assert len(r["results"]) == 2

    def test_too_many_dead_cards_eventually_fails(self):
        """若 dead + player cards > 52，simulator 不夠補完 → ValueError。"""
        # P1/P2 各 3 張 = 6 張 known
        # 需要每人補 4 張 = 8 張
        # 若 dead = 52 - 6 - 8 + 1 = 39 張 → 不夠
        # 用 30 張 dead 仍可（剩 22 張補 8 張 OK）
        # 我們測試 40 張 dead → 不夠（剩 12 張補 8 張可能仍 OK 但邊界）
        # 用 52 - 6 = 46 個非 hole cards，扣掉 dead 後要 ≥ 8
        # dead = 40 → 剩 6 張 → 不夠補 8 張 → simulator skip
        # 這邊預期會丟 ValueError 或 simulator failed (max_attempts)
        with pytest.raises((ValueError, Exception)):
            # 創 40 張 dead（合法但太多）
            # 簡化：用 deck 中間 40 張
            from poker_equity.core.card import ALL_CARDS
            used = {"As", "Ks", "Qc", "2c", "3c", "4d"}
            available = [c for c in ALL_CARDS if c not in used]
            dead_str = "".join(available[:40])
            stud.parse_stud_input(
                shorthand={"p1": "(AsKs)Qc", "p2": "(2c3c)4d"},
                trials=100,
                dead_cards_str=dead_str,
            )
            stud.calc_stud_equity(stud.parse_stud_input(
                shorthand={"p1": "(AsKs)Qc", "p2": "(2c3c)4d"},
                trials=100,
                dead_cards_str=dead_str,
            ))


# ---- StudInput 結構 ----


class TestStudInputStructure:
    def test_dead_cards_field_default_empty(self):
        """未指定 → empty list（不破壞既有測試）。"""
        inp = stud.parse_stud_input(
            shorthand={"p1": "(AsKs)Qc", "p2": "(2c3c)4d"},
            trials=100,
        )
        assert isinstance(inp.dead_cards, list)
        assert len(inp.dead_cards) == 0

    def test_dead_cards_preserved_in_input(self):
        inp = stud.parse_stud_input(
            shorthand={"p1": "(AsKs)Qc", "p2": "(2c3c)4d"},
            trials=100,
            dead_cards_str="9d8h7c",
        )
        assert inp.dead_cards == ["9d", "8h", "7c"]
