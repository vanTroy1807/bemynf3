import asyncio
from concurrent.futures import CancelledError
import io
import json
from pathlib import Path
import threading
import unittest
from unittest.mock import Mock, patch

import chess
from chess.engine import Cp, Mate, MateGiven, EngineTerminatedError

from app.analyzer import analyze
from app.board import draw_board, draw_graph, score_text
from app.engine_manager import discover, stockfish
from app.game_importer import fetch_game, game_id, parse_pgn
from app.metrics import chances, compare, summary
from app.models import Line, Settings

PGN = Path(__file__).with_name("sample.pgn").read_text()
URL = "https://www.chess.com/game/live/123"
FAST = Settings(5, 1, 16)


class ImportTests(unittest.TestCase):
    def test_headers_and_history(self):
        game = parse_pgn(PGN)
        self.assertEqual(game.headers["White"], "River")
        self.assertEqual(game.headers["BlackElo"], "1250")
        self.assertEqual(game.headers["Opening"], "Fool's Mate")
        self.assertEqual(game.headers["TimeControl"], "300+2")
        self.assertEqual(game.end().board().ply(), 4)
        self.assertTrue(game.end().board().is_checkmate())

    def test_invalid(self):
        for bad in ("", "oops", "1. e4 *", "1. e4 e5", "1. e4 garbage 1-0",
                    "1. e4 e4 1-0", "1. -- e5 1-0", "1. e4 1-0 e5",
                    PGN + "\n" + PGN, PGN.replace("0-1", "1-0")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_pgn(bad)

    def test_archive(self):
        data = {"games": [{"url": URL, "pgn": PGN, "end_time": 1}]}
        with patch("app.game_importer.urlopen", return_value=io.StringIO(json.dumps(data))) as get:
            self.assertEqual(fetch_game(URL+"?x=2", "Stone", "2026/01").headers["Result"], "0-1")
            self.assertEqual(get.call_args.args[0].full_url,
                             "https://api.chess.com/pub/player/Stone/games/2026/01")
        with patch("app.game_importer.urlopen", side_effect=TimeoutError):
            with self.assertRaisesRegex(ValueError, "PGN"):
                fetch_game(URL, "Stone", "2026/01")
        with self.assertRaises(ValueError):
            game_id("https://chess.com.example.com/game/live/123")


def comparison(a, b, white=True, same=False):
    best = Line(a, (chess.Move.from_uci("e2e4"),), "e4")
    actual = best if same else Line(b, (chess.Move.from_uci("d2d4"),), "d4")
    return compare(1, white, "", "", best, actual)


class MetricsTests(unittest.TestCase):
    def test_perspective(self):
        white = comparison(Cp(70), Cp(-30))
        black = comparison(Cp(-70), Cp(30), False)
        self.assertEqual(white.cp_loss, 100)
        self.assertEqual(white.accuracy, black.accuracy)
        self.assertEqual(black.cp_loss, 100)
        self.assertEqual(comparison(Cp(0), Cp(50)).cp_loss, 0)

    def test_classes(self):
        self.assertEqual(comparison(Cp(0), Cp(0), same=True).classification, "Best")
        for cp, name in [(10, "Excellent"), (35, "Good"), (80, "Inaccuracy"),
                         (150, "Mistake"), (300, "Blunder")]:
            self.assertEqual(comparison(Cp(0), Cp(-cp)).classification, name)

    def test_accuracy(self):
        self.assertEqual(chances(Cp(0)), 50)
        self.assertEqual(comparison(Cp(0), Cp(0)).accuracy, 100)
        self.assertAlmostEqual(comparison(Cp(0), Cp(-100)).accuracy, 66.25, delta=.1)

    def test_mate(self):
        lost = comparison(Mate(2), Mate(-1))
        self.assertIsNone(lost.cp_loss)
        self.assertEqual(lost.chance_loss, 100)
        self.assertEqual(lost.classification, "Blunder")
        self.assertEqual(chances(MateGiven), 100)
        self.assertEqual(chances(Mate(0)), 0)
        self.assertIsNone(summary([lost], True)[1])

    def test_draw(self):
        canvas = Mock()
        canvas.winfo_width.return_value = canvas.winfo_height.return_value = 500
        board = chess.Board()
        for flip in (True, False):
            draw_board(canvas, board, flip, board.parse_san("e4"), board.parse_san("d4"), None)
        self.assertEqual(canvas.create_rectangle.call_count, 132)
        draw_graph(canvas, [Cp(0), Cp(50), Mate(-1)], 1)
        self.assertEqual(score_text(Mate(-1)), "B M1")


class EngineTests(unittest.TestCase):
    def test_discovery(self):
        self.assertTrue(Path(discover()).is_file())
        with self.assertRaises(FileNotFoundError):
            discover(Path("missing"))

    def test_uci(self):
        async def run():
            async with stockfish(FAST) as engine:
                self.assertIn("Stockfish", engine.id["name"])
                await engine.ping()
            self.assertEqual(engine.returncode.result(), 0)
        asyncio.run(run())

    def test_short_game(self):
        progress = []
        result = analyze(parse_pgn(PGN), FAST, progress.append)
        self.assertEqual(progress, [1, 2, 3, 4, 5])
        self.assertEqual(result.moves[-1].actual.uci, "d8h4")
        self.assertEqual(result.moves[-1].best.score, Mate(-1))
        self.assertEqual(result.final, Mate(0))
        for m in result.moves:
            board = chess.Board(m.before)
            self.assertEqual(board.san(m.actual.pv[0]), m.actual.san)
            board.push(m.actual.pv[0])
            self.assertEqual(board.fen(), m.after)

    def test_special_positions(self):
        for pgn, san in [
            ('[FEN "7k/P7/8/8/8/8/8/4K3 w - - 0 34"]\n\n34. a8=Q+ 1-0', "a8=Q+"),
            ("1. e4 a6 2. e5 d5 3. exd6 1-0", "exd6"),
            ('[FEN "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 9"]\n\n9... O-O 0-1', "O-O"),
            ('[FEN "7k/5K2/8/6Q1/8/8/8/8 w - - 0 1"]\n\n1. Qg6 1/2-1/2', "Qg6")]:
            with self.subTest(san=san):
                result = analyze(parse_pgn(pgn), FAST)
                self.assertEqual(result.moves[-1].actual.san, san)
                if san == "Qg6":
                    self.assertEqual(result.final, Cp(0))

    def test_cancel_and_crash(self):
        for crash in (False, True):
            stop = threading.Event()
            engines = []

            async def interrupt(engine, *args):
                engines.append(engine)
                if crash:
                    engine.transport.kill()
                    await engine.returncode
                    await engine.ping()
                stop.set()
                await asyncio.sleep(5)
                self.fail("Cancellation timed out")

            with self.subTest(crash=crash), patch("app.analyzer.search", interrupt):
                with self.assertRaises(EngineTerminatedError if crash else CancelledError):
                    analyze(parse_pgn(PGN), FAST, cancel=stop)
                self.assertTrue(engines[0].returncode.done())


class NavigationTests(unittest.TestCase):
    def test_review_with_mock_widgets(self):
        from app.ui import App
        ui = App.__new__(App)
        ui.flip = False
        for key in ("meta", "progress", "elapsed", "status", "run", "tree", "position",
                    "toggle", "detail", "canvas", "graph"):
            setattr(ui, key, Mock())
        ui.players = [[Mock() for _ in range(4)] for _ in range(2)]
        ui.counts = [Mock() for _ in range(6)]
        ui.tree.get_children.return_value = ()
        with patch("app.ui.draw_board") as draw, patch("app.ui.draw_graph"):
            ui.load(parse_pgn(PGN))
            ui.result = analyze(ui.game, FAST)
            ui.scores = [m.best.score for m in ui.result.moves] + [ui.result.final]
            ui.populate()
            row = ui.tree.insert.call_args.kwargs["values"]
            self.assertEqual(row[:3], ["2...", "Qh4#", "Qh4#"])
            ui.go(3)
            self.assertEqual(draw.call_args.args[4].uci(), "d8h4")
            ui.toggle_view()
            self.assertIsNone(draw.call_args.args[4])
            self.assertTrue(draw.call_args.args[1].is_checkmate())
            ui.rotate()
            ui.step(-1)
            self.assertEqual(draw.call_args.args[1].fen(), ui.result.moves[-1].before)
