"""自訂例外類別。

Wei 是 Python 新手，所有錯誤訊息都用繁體中文。
JSON 模式時，這些例外會被 cli.py 捕捉並轉成 error JSON。
"""


class EquityCalcError(Exception):
    """所有 equity calculator 錯誤的共同基底。"""

    code = "INTERNAL_ERROR"

    def __init__(self, message_zh: str, message_en: str = "", **details):
        super().__init__(message_zh)
        self.message_zh = message_zh
        self.message_en = message_en or message_zh
        self.details = details


class InvalidCardError(EquityCalcError):
    """牌字串無效（如 'Bs'、'10c'）。"""

    code = "INVALID_CARD"


class DuplicateCardError(EquityCalcError):
    """重複牌（如 'AsAs'，或兩玩家拿到同一張）。"""

    code = "DUPLICATE_CARD"


class WrongCardCountError(EquityCalcError):
    """張數不對（如 PLO 給 3 張、Hold'em 給 1 張）。"""

    code = "WRONG_CARD_COUNT"


class UnknownGameError(EquityCalcError):
    """未支援的遊戲簡稱。"""

    code = "UNKNOWN_GAME"


class MissingPlayerError(EquityCalcError):
    """玩家數不夠（至少 2 人）。"""

    code = "MISSING_PLAYER"


class BoardTooLongError(EquityCalcError):
    """Board > 5 張。"""

    code = "BOARD_TOO_LONG"
