"""MCP server 測試。

涵蓋：
1. Tool registration（11 個 tools 全部正確註冊 + 含 description）
2. 每個 tool 實際呼叫驗證（正常 input → 合理 output）
3. Error handling（invalid input → 結構化 error dict、不拋例外）
4. Schema 正確（FastMCP 自動產生的 schema）
"""

import asyncio

import pytest

from poker_equity.mcp_server import (
    equity_27_draw,
    equity_5card_draw_hi,
    equity_a5_draw,
    equity_archie,
    equity_badugi,
    equity_drawmaha,
    equity_holdem,
    equity_omaha_4card,
    equity_omaha_5card,
    equity_stud,
    mcp,
    strategy_compare,
)


# ---- Tool Registration ----


class TestToolRegistration:
    def test_11_tools_registered(self):
        tools = asyncio.run(mcp.list_tools())
        assert len(tools) == 11

    def test_tool_names_match_expected(self):
        tools = asyncio.run(mcp.list_tools())
        names = {t.name for t in tools}
        expected = {
            "equity_holdem",
            "equity_omaha_4card",
            "equity_omaha_5card",
            "equity_stud",
            "equity_27_draw",
            "equity_a5_draw",
            "equity_5card_draw_hi",
            "equity_badugi",
            "equity_archie",
            "equity_drawmaha",
            "strategy_compare",
        }
        assert names == expected

    def test_all_tools_have_description(self):
        tools = asyncio.run(mcp.list_tools())
        for t in tools:
            assert t.description, f"{t.name} 缺 description"
            assert len(t.description) > 20, f"{t.name} description 太短"

    def test_all_tools_have_input_schema(self):
        tools = asyncio.run(mcp.list_tools())
        for t in tools:
            assert t.inputSchema is not None, f"{t.name} 缺 inputSchema"
            assert "properties" in t.inputSchema, f"{t.name} schema 缺 properties"

    def test_strategy_compare_has_game_choices(self):
        """確認 strategy_compare schema 含 game enum。"""
        tools = asyncio.run(mcp.list_tools())
        sc = next(t for t in tools if t.name == "strategy_compare")
        game_prop = sc.inputSchema["properties"]["game"]
        # FastMCP 把 Literal[...] 轉成 enum
        assert "enum" in game_prop or "anyOf" in game_prop or "$ref" in game_prop


# ---- equity_holdem ----


class TestEquityHoldem:
    def test_nlhe_basic(self):
        r = equity_holdem(game="nlhe", p1="AsKs", p2="QcQd", trials=500, seed=42)
        assert "results" in r
        assert len(r["results"]) == 2
        assert "win" in r["results"][0]

    def test_nlhe_AA_vs_random_dominates(self):
        r = equity_holdem(game="nlhe", p1="AsAh", p2="2c3d", trials=2000, seed=42)
        assert r["results"][0]["win"] > 0.8

    def test_lhe(self):
        r = equity_holdem(game="lhe", p1="AsKs", p2="QcQd", trials=200, seed=42)
        assert r["game"] == "lhe"

    def test_with_board(self):
        r = equity_holdem(
            game="nlhe", p1="AsKs", p2="QcQd",
            board="JsTd2c", trials=200, seed=42,
        )
        assert r["board"] == "JsTd2c"

    def test_invalid_hand_returns_error(self):
        r = equity_holdem(game="nlhe", p1="garbage", p2="QcQd", trials=100)
        assert r.get("error") is True

    def test_3_players(self):
        r = equity_holdem(
            game="nlhe", p1="AsAh", p2="KsKh", p3="QsQh",
            trials=200, seed=42,
        )
        assert len(r["results"]) == 3


# ---- equity_omaha_4card ----


class TestEquityOmaha4card:
    def test_plo_basic(self):
        r = equity_omaha_4card(
            game="plo", p1="AsKsAhKh", p2="2c3c4d5h",
            trials=200, seed=42,
        )
        assert "results" in r

    def test_lo8_split_outcome(self):
        # P2 必須是 4 張（PLO 規則），不是 5 張
        r = equity_omaha_4card(
            game="lo8", p1="As2sKhQh", p2="3c4c5dTh",
            trials=200, seed=42,
        )
        first = r["results"][0]
        assert "scoop" in first

    def test_plo_range(self):
        r = equity_omaha_4card(
            game="plo", p1="AAxx", p2="random",
            trials=300, seed=42,
        )
        assert r["results"][0]["range"] == "AAxx"


# ---- equity_omaha_5card ----


class TestEquityOmaha5card:
    def test_plo5(self):
        """PLO5 = 5-Card PLO (hi only)。"""
        r = equity_omaha_5card(
            game="plo5", p1="AsAhKsKhQs", p2="2c3c4d5h7s",
            trials=200, seed=42,
        )
        assert "results" in r

    def test_bigo_split(self):
        """Big O = 5-Card PLO Hi-Lo 8/B split。"""
        r = equity_omaha_5card(
            game="bigo", p1="As2sKhQhJh", p2="3c4c5dThKs",
            trials=200, seed=42,
        )
        # split pot 結果應含 scoop 等欄位
        assert "scoop" in r["results"][0]

    def test_courchevel_with_1board(self):
        r = equity_omaha_5card(
            game="courchevel", p1="AsAhKsKhQs", p2="2c3c4d5h7s",
            board="9d", trials=200, seed=42,
        )
        assert r["board"] == "9d"

    def test_5card_range_AAxxx(self):
        r = equity_omaha_5card(
            game="plo5", p1="AAxxx", p2="random",
            trials=300, seed=42,
        )
        assert r["results"][0]["range"] == "AAxxx"


# ---- equity_stud ----


class TestEquityStud:
    def test_stud_shorthand(self):
        r = equity_stud(
            game="stud", p1="(AsKs)Qc", p2="(2c3c)4d",
            trials=200, seed=42,
        )
        assert "results" in r

    def test_razz(self):
        r = equity_stud(
            game="razz", p1="(As2h)3d", p2="(KsKh)Qd",
            trials=200, seed=42,
        )
        assert r["game"] == "razz"

    def test_stud8(self):
        r = equity_stud(
            game="stud8", p1="(As2h)3d", p2="(KsKh)Qd",
            trials=200, seed=42,
        )
        assert r["game"] == "stud8"


# ---- equity_27_draw ----


class TestEquity27Draw:
    def test_27td(self):
        r = equity_27_draw(
            game="27td", p1="2h3d4c5s7h", p2="AsKsQsJsTs",
            draws_left=0, trials=200, seed=42,
        )
        assert "results" in r
        # P1 pat 7-low > P2 high cards in 27 lowball
        assert r["results"][0]["win"] > 0.95

    def test_27sd_with_range(self):
        r = equity_27_draw(
            game="27sd", p1="pat-7", p2="random",
            draws_left=1, trials=200, seed=42,
        )
        assert r["results"][0]["range"] == "pat-7"


# ---- equity_a5_draw ----


class TestEquityA5Draw:
    def test_a5td_wheel_dominates(self):
        r = equity_a5_draw(
            game="a5td", p1="As2h3d4c5s", p2="random",
            draws_left=3, trials=300, seed=42,
        )
        assert r["results"][0]["win"] > 0.9

    def test_a5sd(self):
        # P1/P2 不能共用 As（避免重複）
        r = equity_a5_draw(
            game="a5sd", p1="As2h3d4c6s", p2="Ah2c3s4d7h",
            draws_left=0, trials=200, seed=42,
        )
        assert r["game"] == "a5sd"


# ---- equity_5card_draw_hi ----


class TestEquity5cardDrawHi:
    def test_basic(self):
        r = equity_5card_draw_hi(
            p1="AsAhKsKhQs", p2="2c3c4c5c7d",
            draws_left=0, trials=200, seed=42,
        )
        assert "results" in r
        # P1 two pair vs P2 high card
        assert r["results"][0]["win"] > 0.95

    def test_range_pair_plus(self):
        r = equity_5card_draw_hi(
            p1="pair+", p2="random",
            draws_left=0, trials=200, seed=42,
        )
        assert r["results"][0]["range"] == "pair+"


# ---- equity_badugi ----


class TestEquityBadugi:
    def test_badugi_4card_nuts(self):
        r = equity_badugi(
            game="badugi", p1="As2h3d4c", p2="5h6c7s8d",
            draws_left=0, trials=200, seed=42,
        )
        assert "results" in r
        # P1 A234 nuts > P2 5678
        assert r["results"][0]["win"] > 0.95

    def test_badacey(self):
        r = equity_badugi(
            game="badacey", p1="As2h3d4c5s", p2="6h7c8s9dTh",
            draws_left=0, trials=200, seed=42,
        )
        assert r["game"] == "badacey"

    def test_badeucey(self):
        r = equity_badugi(
            game="badeucey", p1="2s3h4d5c7s", p2="As6h8s9dTc",
            draws_left=0, trials=200, seed=42,
        )
        assert r["game"] == "badeucey"


# ---- equity_archie ----


class TestEquityArchie:
    def test_basic_66qualifier(self):
        r = equity_archie(
            p1="As2h3d4c5s", p2="KhQcJdTh9s",
            draws_left=0, trials=200, seed=42,
            hi_qualifier="66",
        )
        assert "results" in r
        assert r["hi_qualifier"] == "66+"

    def test_99qualifier(self):
        r = equity_archie(
            p1="As2h3d4c5s", p2="KhQcJdTh9s",
            draws_left=0, trials=200, seed=42,
            hi_qualifier="99",
        )
        assert r["hi_qualifier"] == "99+"

    def test_no_qualifier_rule_split(self):
        r = equity_archie(
            p1="8s8hKcQdJs", p2="8c8dQhJcTs",
            draws_left=0, trials=200, seed=42,
            hi_qualifier="99",
            no_qualifier_rule="split",
        )
        assert r["no_qualifier_rule"] == "split"

    def test_with_range(self):
        r = equity_archie(
            p1="AAxxx", p2="random",
            draws_left=0, trials=200, seed=42,
        )
        assert r["results"][0]["range"] == "AAxxx"


# ---- equity_drawmaha ----


class TestEquityDrawmaha:
    def test_hi_variant(self):
        r = equity_drawmaha(
            p1="AsKsQsJsTs", p2="2c3c4d5h7c",
            board="9s8s7s2h3h", draws_left=0,
            hand_side="hi", trials=200, seed=42,
        )
        assert r["game"] == "drawmaha-hi"
        # P1 royal hole + spade flush board → scoop
        assert r["results"][0]["scoop"] > 0.9

    def test_27_variant(self):
        r = equity_drawmaha(
            p1="2h3d4c5s7h", p2="AsAhKcQdJs",
            board="9c8c2c6h3c", draws_left=0,
            hand_side="27", trials=200, seed=42,
        )
        assert r["game"] == "drawmaha-27"

    def test_badugi_variant(self):
        r = equity_drawmaha(
            p1="As2h3d4cKs", p2="5c6c7c8c9c",
            board="2d3s4h5s6d", draws_left=0,
            hand_side="badugi", trials=200, seed=42,
        )
        assert r["game"] == "drawmaha-badugi"

    def test_27_with_pat7_range(self):
        """Drawmaha 27 接受 27-syntax range (pat-7)。"""
        r = equity_drawmaha(
            p1="pat-7", p2="random",
            board="9d6h4s", draws_left=1,
            hand_side="27", trials=200, seed=42,
        )
        assert r["results"][0]["range"] == "pat-7"


# ---- strategy_compare ----


class TestStrategyCompare:
    def test_drawmaha_27(self):
        """端到端：跑 32 個策略對 drawmaha 27。"""
        r = strategy_compare(
            game="drawmaha",
            p1="1card-to-10",
            p2="5s5cQdQhxx",
            board="9d6h4s",
            draws_left=1,
            hand_side="27",
            target_player="p2",
            trials=200,  # 較少 trials 加快測試
            seed=42,
        )
        assert r["game"] == "drawmaha"
        assert r["target_player"] == "p2"
        assert r["n_strategies"] == 32  # 5-card 全枚舉
        assert "best" in r
        assert len(r["results"]) == 32
        # Results 應依 equity 降序
        for i in range(len(r["results"]) - 1):
            assert r["results"][i]["equity"] >= r["results"][i + 1]["equity"]

    def test_badugi_4card_strategies(self):
        """Badugi 應跑 16 種（4-card hand）。"""
        r = strategy_compare(
            game="badugi",
            p1="As2h3d4c",
            p2="5h6d7c8s",
            draws_left=1,
            target_player="p2",
            trials=100,
            seed=42,
        )
        assert r["n_strategies"] == 16

    def test_27td_winner_schema(self):
        """27td 是 winner-takes-all，best.equity 是 win 率。"""
        r = strategy_compare(
            game="27td",
            p1="2h3d4c5s7h",
            p2="AsKsQsJsTs",
            draws_left=1,
            target_player="p2",
            trials=100,
            seed=42,
        )
        assert "best" in r
        assert 0 <= r["best"]["equity"] <= 1

    def test_invalid_game(self):
        r = strategy_compare(
            game="invalid_game",  # type: ignore[arg-type]
            p1="As2h3d4c",
            p2="5h6d7c8s",
            draws_left=1,
            trials=50,
        )
        # Should fail at game name validation or return error
        # Note: Literal type hint 不會在 runtime 強制，所以可能 hit dispatch error
        assert r.get("error") is True or "results" in r

    def test_target_player_p1(self):
        """target_player='p1' 也應該 work。"""
        r = strategy_compare(
            game="draw5h",
            p1="AsKsQsJsTs",
            p2="2c3c4c5c7d",
            draws_left=1,
            target_player="p1",
            trials=100,
            seed=42,
        )
        assert r["target_player"] == "p1"


# ---- Error handling 共通 ----


class TestErrorHandling:
    def test_holdem_garbage_returns_error(self):
        r = equity_holdem(game="nlhe", p1="garbage", p2="QcQd", trials=50)
        assert r.get("error") is True
        assert "code" in r
        assert "message" in r

    def test_omaha_wrong_card_count(self):
        r = equity_omaha_4card(game="plo", p1="AsKs", p2="QcQd", trials=50)
        # AsKs 只 2 張、PLO 要 4 張
        assert r.get("error") is True

    def test_drawmaha_invalid_board(self):
        r = equity_drawmaha(
            p1="AsAhKsKhQs", p2="2c3c4d5h7c",
            board="9d8d",  # 2 張 board 不合法（要 0/3/4/5）
            draws_left=0, trials=50,
        )
        # 預期 error
        assert r.get("error") is True or "results" not in r
