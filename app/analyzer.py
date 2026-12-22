import asyncio
from concurrent.futures import CancelledError

import chess.engine

from .engine_manager import search, stockfish
from .metrics import compare
from .models import Analysis, Line, Settings


async def _review(game, settings, progress):
    board = game.board()
    reviews = []
    async with stockfish(settings) as engine:
        for move in game.mainline_moves():
            before = board.fen()
            number, color = board.fullmove_number, board.turn
            score, pv = await search(engine, board, settings)
            best = Line(score, pv, board.san(pv[0]))
            if move == pv[0]:
                actual = best
            else:
                score, pv = await search(engine, board, settings, move)
                actual = Line(score, pv, board.san(move))
            board.push(move)
            if board.is_game_over():
                if board.is_checkmate():
                    score = chess.engine.Mate(1 if color else -1)
                    final = chess.engine.MateGiven if color else chess.engine.Mate(0)
                else:
                    score = final = chess.engine.Cp(0)
                actual = Line(score, (move,), actual.san)
                if best.pv[0] == move:
                    best = actual
            reviews.append(compare(number, color, before, board.fen(), best, actual))
            progress(len(reviews))
        if not board.is_game_over():
            final, _ = await search(engine, board, settings)
        progress(len(reviews) + 1)
        return Analysis(settings, engine.id["name"], reviews, final)


async def _run(game, settings, progress, cancel):
    task = asyncio.create_task(_review(game, settings, progress))
    while not task.done():
        if cancel and cancel.is_set():
            task.cancel()
            break
        await asyncio.wait([task], timeout=0.1)
    try:
        return await task
    except asyncio.CancelledError:
        raise CancelledError from None


def analyze(game, settings=Settings(), progress=lambda count: None, cancel=None):
    return asyncio.run(_run(game, settings, progress, cancel))
