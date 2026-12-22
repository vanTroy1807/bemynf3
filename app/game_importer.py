import io
import json
import re
from urllib.request import Request, urlopen

import chess
import chess.pgn


class StrictBuilder(chess.pgn.GameBuilder):
    def handle_error(self, error):
        raise ValueError(f"Invalid PGN: {error}") from error

    def visit_result(self, result):
        if self.game.headers["Result"] not in ("*", result):
            raise ValueError("Conflicting game results.")
        super().visit_result(result)


def parse_pgn(text: str) -> chess.pgn.Game:
    stream = io.StringIO(text.lstrip("\ufeff").strip())
    game = chess.pgn.read_game(stream, Visitor=StrictBuilder)
    if not game or not game.variations or stream.read().strip():
        raise ValueError("Provide one PGN with legal moves.")
    if game.headers["Result"] not in ("1-0", "0-1", "1/2-1/2"):
        raise ValueError("Only completed games with a final result can be reviewed.")
    board = game.board()
    if type(board) is not chess.Board or board.chess960 or not board.is_valid():
        raise ValueError("Expected a valid standard chess starting position.")
    # python-chess skips unrecognized text between moves.
    moves = re.sub(r"(?m)^\s*\[.*\]\s*$|^%.*$|;.*$|\{[^}]*\}", " ", text.lstrip("\ufeff"))
    tokens = re.sub(r"\d+\.+|\$\d+|[()+#!?]", " ", moves).split()
    if any(t in ("1-0", "0-1", "1/2-1/2", "*") for t in tokens[:-1]):
        raise ValueError("Unexpected moves after the result.")
    if any(not chess.pgn.MOVETEXT_REGEX.fullmatch(t) for t in tokens):
        raise ValueError("Unrecognized text in PGN moves.")
    for move in game.mainline_moves():
        if not move or board.is_game_over() or not board.is_legal(move):
            raise ValueError("Invalid move or moves after game end.")
        board.push(move)
    if board.is_game_over() and board.result() != game.headers["Result"]:
        raise ValueError("Result conflicts with the final position.")
    return game


def game_id(url):
    match = re.fullmatch(
        r"https://(?:www\.)?chess\.com/(?:analysis/)?game/(live|daily)/(\d+)(?:/[^?#]*)?(?:[?#].*)?",
        url.strip(), re.I)
    if not match:
        raise ValueError("Expected https://www.chess.com/game/live/123 or /game/daily/123.")
    return match[1].lower(), match[2]


def fetch_game(url, username, month):
    target = game_id(url)
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,50}", username) or not re.fullmatch(
            r"\d{4}/(0[1-9]|1[0-2])", month):
        raise ValueError("Enter a player name and UTC end month (YYYY/MM).")
    req = Request(f"https://api.chess.com/pub/player/{username}/games/{month}",
                  headers={"User-Agent": "LocalChessReview/0.1 (desktop PGN importer)"})
    try:
        with urlopen(req, timeout=12) as response:
            data = json.load(response)
        for item in data["games"]:
            if item.get("end_time") and game_id(item["url"]) == target:
                game = parse_pgn(item["pgn"])
                for side in ("white", "black"):
                    player = item.get(side, {})
                    for key, tag in (("username", side.title()), ("rating", side.title()+"Elo")):
                        if player.get(key) and game.headers.get(tag, "?") == "?":
                            game.headers[tag] = str(player[key])
                return game
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"Could not load a completed game ({exc}). Import its PGN instead.") from exc
    raise ValueError("Completed game absent from this archive. Check the month or import its PGN instead.")
