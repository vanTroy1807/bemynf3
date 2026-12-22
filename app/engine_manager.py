import asyncio
from contextlib import asynccontextmanager, suppress
import os
from pathlib import Path

import chess.engine

BINARY = Path(__file__).resolve().parents[1] / "engine/stockfish/stockfish-linux-x86-64-universal"


def discover(path=BINARY):
    if not path.is_file() or not os.access(path, os.X_OK):
        raise FileNotFoundError(f"Stockfish missing or not executable: {path}")
    return str(path)


@asynccontextmanager
async def stockfish(settings):
    async with asyncio.timeout(10):
        transport, engine = await chess.engine.popen_uci(discover())
    try:
        async with asyncio.timeout(10):
            await engine.ping()
            await engine.configure({"Threads": settings.threads, "Hash": settings.hash_mb})
        yield engine
    finally:
        try:
            with suppress(TimeoutError, chess.engine.EngineTerminatedError, BrokenPipeError):
                await asyncio.wait_for(engine.quit(), 2)
        finally:
            transport.close()
            await asyncio.wait_for(asyncio.shield(engine.returncode), 3)


async def search(engine, board, settings, move=None):
    async with asyncio.timeout(120):
        info = await engine.analyse(board, chess.engine.Limit(depth=settings.depth),
                                    root_moves=[move] if move else None)
    if not info.get("pv") or "score" not in info:
        raise chess.engine.EngineError("Stockfish returned no continuation.")
    return info["score"].white(), tuple(info["pv"])
