"""Drawmaha（5-card Hole + 5-card Community + 1 Draw + Board/Hand Split）測試。

3 變體：hi / 27 / badugi
"""

import pytest

from poker_equity.exceptions import MissingPlayerError, WrongCardCountError
from poker_equity.games import drawmaha


def _eq(p1, p2, board="", draws_left=0, hand_side="hi", trials=500, seed=42, policy="basic"):
    """draws_left=0 + basic policy → 直接評估給定 board state。"""
    inp = drawmaha.parse_drawmaha_input(
        p_hands={"p1": p1, "p2": p2},
        board_str=board,
        draws_left=draws_left,
        max_draws=1,
        hand_side=hand_side,
        policy_name=policy,
        trials=trials,
        seed=seed,
    )
    return drawmaha.calc_drawmaha_equity(inp)


# ---- Input validation ----


class TestInputValidation:
    def test_5_cards_required(self):
        with pytest.raises(WrongCardCountError):
            drawmaha.parse_drawmaha_input(
                p_hands={"p1": "AsKsQsJs", "p2": "xxxxxxxxxx"},
                draws_left=1,
            )

    def test_invalid_hand_side(self):
        with pytest.raises(ValueError):
            drawmaha.parse_drawmaha_input(
                p_hands={"p1": "AsKsQsJsTs", "p2": "xxxxxxxxxx"},
                draws_left=1,
                hand_side="invalid",
            )

    def test_board_2_rejected(self):
        with pytest.raises(ValueError):
            drawmaha.parse_drawmaha_input(
                p_hands={"p1": "AsKsQsJsTs", "p2": "2c3c4h5c7c"},
                draws_left=0,
                board_str="9d8d",
            )

    def test_board_0_3_4_5_OK(self):
        for b in ["", "9d8d7d", "9d8d7d6h", "9d8d7d6h5c"]:
            inp = drawmaha.parse_drawmaha_input(
                p_hands={"p1": "AsKsQsJsTs", "p2": "2c3c4h5h7c"},
                board_str=b,
                draws_left=0,
            )
            assert len(inp.board) == len(b) // 2

    def test_only_one_player(self):
        with pytest.raises(MissingPlayerError):
            drawmaha.parse_drawmaha_input(
                p_hands={"p1": "AsKsQsJsTs"},
                draws_left=1,
            )


# ---- Drawmaha Hi variant ----


class TestDrawmahaHi:
    def test_smoke_runs(self):
        r = _eq("AsAhKsKhQs", "2c3c4h5h7c", board="9d8d7d2h3h", trials=100, hand_side="hi")
        assert r["game"] == "drawmaha-hi"
        assert "results" in r
        assert len(r["results"]) == 2

    def test_hand_side_evaluator_uses_hole_only(self):
        """Hand side 純看 hole；board 對 hand side 無影響。

        P1 hole = royal flush 5 hole → hand side hi 必贏（無關 board）
        P2 hole = junk 5 cards
        """
        r = _eq(
            "AsKsQsJsTs", "2c3c4h7d8h",
            board="9c9d9hKcQc",
            trials=200, hand_side="hi", seed=42,
        )
        # P1 hand side: royal flush → 100% win hand side
        assert r["results"][0]["hand_win_rate"] > 0.99

    def test_pure_hand_winner_no_board(self):
        """純 hand side winner（P1 hand 強，P2 board 強）→ 50/50 split。

        實際很難構造，這 test 簡化為 sanity check。
        """
        r = _eq(
            "AsKsQsJsTs", "2c3c4h7d8h",
            board="9c9d9hKcQc",
            trials=300, hand_side="hi", seed=42,
        )
        # P1 hand 100% win，但 board side 可能 P2 也有戲（用 P2 cards + board 9c9d9h → trips）
        # 至少 P1 拿 hand 半（≥ 0.5 equity）
        assert r["results"][0]["equity"] >= 0.45


# ---- Drawmaha 2-7 variant ----


class TestDrawmaha27:
    def test_smoke_runs(self):
        r = _eq(
            "2h3d4c5s7h", "AsAhKcQdJs",
            board="9c8c7c6h2c",
            trials=100, hand_side="27", seed=42,
        )
        assert r["game"] == "drawmaha-27"

    def test_pat_7_low_dominates_hand_side(self):
        """P1 pat 7-low (2-3-4-5-7 unpaired no-flush) → hand side 27 必贏 P2 high cards。

        P2 = AsAhKcQdJs（pair AA + KQJ）→ 2-7 中 A 是 high → 沒 low
        """
        r = _eq(
            "2h3d4c5s7h", "AsAhKcQdJs",
            board="9c8c2c6h3c",  # 隨機 board (避開衝突: 7c 也可，但用 2c 但 2c 衝突 P1 沒有 2c → 改 OK)
            trials=300, hand_side="27", seed=42,
        )
        # 修正：P1 hole = 2h3d4c5s7h, board 含 2c 不衝突 (花不同)
        # P1 hand side: 23457 = pat 7-low
        # P2 hand side: AAKQJ = pair AA (high)
        # 在 2-7 中：23457 (low hand) vs AAKQJ (pair) → 23457 贏（lowest hand wins）
        assert r["results"][0]["hand_win_rate"] > 0.95


# ---- Drawmaha Badugi variant ----


class TestDrawmahaBadugi:
    def test_smoke_runs(self):
        r = _eq(
            "As2h3d4cKs", "5c6h7d8s9c",
            board="2c3c4d5d6c",
            trials=100, hand_side="badugi", seed=42,
        )
        assert r["game"] == "drawmaha-badugi"

    def test_4card_badugi_dominates(self):
        """P1 hole 含 4-card Badugi nuts (As2h3d4c) → hand side badugi 必贏 P2 同花/同 rank junk。

        P1 = As2h3d4cKs：4-card Badugi nuts (A234 rainbow) + Ks
        P2 = 5h6h7h8h9h：5 張同花 → 只能做 1-card badugi
        """
        r = _eq(
            "As2h3d4cKs", "5c6c7c8c9c",  # P2 5 張同花 → 只 1-card Badugi
            board="2d3s4h5s6d",  # 隨機 board
            trials=300, hand_side="badugi", seed=42,
        )
        # P1 hand side: A-2-3-4 4-card Badugi (nuts)
        # P2 hand side: 5 張同花 → 只能取 1 張為 1-card Badugi
        # → P1 hand side 必贏
        assert r["results"][0]["hand_win_rate"] > 0.99


# ---- Split outcome ----


class TestSplit:
    def test_50_50_when_each_wins_one_side(self):
        """設計 case：P1 hand 必贏、P2 board 必贏 → 50/50 split。

        理想設計需要精細控制，這裡 sanity check：equity 介於 0.45-0.55 範圍。
        """
        # 用 hi variant 因為 board side 與 hand side 都是 hi 評估
        # P1 hole = AsKsQsJsTs (royal flush hole) → hand side 必贏
        # 但 board side P1 cards 也很強 → 不容易純 split
        # 改用：P1 strong hand (royal hole), P2 strong board (board makes P2 quads)
        # P2 = 9c9d + ... board 9h9s + 其他
        r = _eq(
            "AsKsQsJsTs", "9c9d2h3c4c",
            board="9h9s7d2d6h",  # board: 9h9s 讓 P2 quads (9c+9d+9h+9s)
            trials=200, hand_side="hi", seed=42,
        )
        # P1 hand side: royal flush → 100% win hand side
        # P2 board side: 9c+9d hole + 9h+9s board → quads 9 → 必贏 board side
        # → 50/50
        assert abs(r["results"][0]["equity"] - 0.5) < 0.05
        assert abs(r["results"][1]["equity"] - 0.5) < 0.05

    def test_scoop_outcome(self):
        """P1 royal flush hole + board 也讓 P1 強（spade flush）→ P1 scoop。

        P1 = AsKsQsJsTs (royal hole, all spades)
          - Hand side hi: royal flush → 100% 必贏
          - Board side: 用 As+Ks + 3 spade board cards → spade flush A-high
        P2 = 2c3c4d5h7c (junk)
          - Board side: 用 2c+3c + 2h+3h + 1 → 2 pair (best case)
        Board = 9s8s7s2h3h（3 張 spade 給 P1 board flush + 2h3h 給 P2 2-pair）
        → P1 SCOOP（雙邊都贏）
        """
        r = _eq(
            "AsKsQsJsTs", "2c3c4d5h7c",
            board="9s8s7s2h3h",
            trials=200, hand_side="hi", seed=42,
        )
        # P1 hand: royal flush → win hand
        # P1 board: As+Ks + 9s8s7s = A-high spade flush → win board (P2 至多 2 pair)
        # → P1 scoop > 90%
        assert r["results"][0]["scoop"] > 0.9


# ---- Reproducibility ----


class TestReproducibility:
    def test_same_seed(self):
        r1 = _eq(
            "AsKsQsJsTs", "2c3c4h5h7c",
            board="9d8d7d2h3h",
            draws_left=1, trials=200, seed=99, hand_side="hi",
        )
        r2 = _eq(
            "AsKsQsJsTs", "2c3c4h5h7c",
            board="9d8d7d2h3h",
            draws_left=1, trials=200, seed=99, hand_side="hi",
        )
        assert r1["results"][0]["equity"] == r2["results"][0]["equity"]


# ---- Result structure ----


class TestResultStructure:
    def test_has_required_fields(self):
        r = _eq("AsAhKsKhQs", "2c3c4h5h7c", board="9d8d7d2h3h", trials=100)
        assert r["game"] == "drawmaha-hi"
        assert "hand_side" in r
        assert r["hand_side"] == "hi"
        assert "board" in r
        assert "results" in r
        first = r["results"][0]
        # Drawmaha 用 board_only/hand_only 命名（不是 hi/lo）
        assert "board_only" in first
        assert "hand_only" in first
        assert "scoop" in first
        assert "equity" in first
        assert "board_win_rate" in first
        assert "hand_win_rate" in first

    def test_hand_side_27_label(self):
        r = _eq(
            "2h3d4c5s7h", "AsAhKcQdJs",
            board="9c8c2c6h3c",
            trials=50, hand_side="27", seed=42,
        )
        assert r["game"] == "drawmaha-27"
        assert r["hand_side"] == "27"

    def test_hand_side_badugi_label(self):
        r = _eq(
            "As2h3d4cKs", "5c6c7c8c9c",
            board="2d3s4h5s6d",
            trials=50, hand_side="badugi", seed=42,
        )
        assert r["game"] == "drawmaha-badugi"
        assert r["hand_side"] == "badugi"
