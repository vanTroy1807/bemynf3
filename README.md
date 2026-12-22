# Chess Review 0.1

Local, single-window review of completed standard chess games. Python, Tk/ttk and one local Stockfish process per analysis. File and clipboard imports work offline. Only public archive lookup needs the network.

## Run on Arch Linux

This workspace already has a virtual environment and the extracted engine. In the project directory run

```bash
source .venv/bin/activate
python main.py
```

Alternatively, run `.venv/bin/python main.py`. Use a graphical session with Xwayland under Hyprland. For a fresh setup, the Arch packages are `python` (3.12+), `tk`, `noto-fonts` and `noto-fonts-extra` for Noto Sans Symbols 2. Check glyph availability with `fc-match "Noto Sans Symbols 2"`. Install missing prerequisites with your package manager, then run as your normal user

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

The only pip dependency is `chess`, the library distributed by python-chess. Engine files and the virtual environment are ignored by Git. On a fresh checkout, place the official x86-64 universal release in `engine/` and extract once

```bash
python - <<'PY'
import tarfile
with tarfile.open("engine/stockfish-linux-x86-64-universal.tar.gz") as archive:
    archive.extractall("engine", filter="data")
PY
chmod u+x engine/stockfish/stockfish-linux-x86-64-universal
python -m unittest -v
python main.py
```

This installation uses Stockfish 19. For a different build change `BINARY` in `app/engine_manager.py`. Adjust `Settings` in `app/models.py` for threads and hash (4 and 256 MiB by default). Quick, Standard and Deep request depths 12, 16 and 20. Standard is the default. Startup and configuration each allow 10 seconds and each search allows 120 seconds.

## Review a game

1. Try **Import PGN** with [the sample](tests/sample.pgn), or **Paste PGN** with one completed game. Use UTF-8, a legal main line and a final result (1-0, 0-1 or 1/2-1/2). Custom standard positions with FEN are supported. The parser retains the headers and move tree. Only the main line is reviewed.
2. For **Load URL**, paste a link like `https://www.chess.com/game/live/123` or a daily game link. Enter either player's username and the UTC month the game ended in `YYYY/MM` form. The app requests the [Chess.com public archive](https://www.chess.com/news/view/published-data-api) at `https://api.chess.com/pub/player/{username}/games/{YYYY}/{MM}` and matches the type and ID locally. Only entries with an end time and completed PGN qualify. No login, page scraping or game upload. The archive may lag, be unavailable or lack the game. In that case open the completed game on Chess.com, use Share/Download to obtain its PGN, then paste or import it.
3. Select a depth and **Analyse Game**. Progress counts each starting position plus the final position. You can navigate while the worker runs. Cancel discards the new run and keeps any previous complete review of that game.
4. Select a row to see the position **before** that move. Gold marks the played squares. The blue arrow and best line refer to that starting position. **After** shows the resulting board without the arrow. The detail panel still compares the selected move from its starting position. First, Prev, Next, Last, arrow keys and graph clicks navigate positions. Flip rotates the board and bar.
5. White-positive scores are in pawns. The move table shows the played continuation's root score. The board and graph use independent best-play evaluations at each displayed position, so they can differ from the preceding move's constrained score. The graph clips at ±6 pawns with White above and Black below. M marks mate separately. W M3 means White can force mate in three. The bar shows estimated White and Black chances. Counts are White / Black. ACPL means average centipawn loss and pp means percentage points.

## Scoring

For each ply, search the full position with its history, then constrain Stockfish to the played root move at the same depth if it differs from the first choice. Reuse the first line when it matches. Keep the engine's transposition table throughout the game. Avoid FEN-only caching because repetition history matters. Resolve terminal boards by chess rules. A resignation or timeout may end the game in a playable position, so the last evaluation can disagree with the recorded result.

The engine returns White-relative scores. For comparison, use the mover's perspective (negate for Black). Centipawn loss is `max(0, best - played)`. ACPL averages only numeric comparisons. Mate scores never become centipawns. A dash means unavailable.

**Local accuracy** uses the [Lichess per-move equations](https://lichess.org/page/accuracy) with a simple arithmetic mean per player. It is independent of Chess.com's proprietary score and differs from Lichess game aggregation.

- Estimated chances in percent are `100 / (1 + exp(-0.00368208 × cp))`. Forced wins and losses map to 100 and 0. This treats all mate distances alike.
- Let D be `max(0, chances(best) - chances(played))` in percentage points. Zero loss scores 100. Otherwise clamp `103.1668 × exp(-0.04354 × D) - 3.1669` to 0–100.
- An exact engine choice is **Best**. For other moves the inclusive upper bounds on D are **Excellent** 2, **Good** 5, **Inaccuracy** 10 and **Mistake** 20. Larger losses are **Blunder**. These are prototype thresholds in `app/metrics.py`. Independent searches can disagree, especially at low depth. A better constrained score incurs zero loss.

## Code and checks

- `main.py` launches `app/ui.py`. Tk stays on the main thread and polls a queue. `app/board.py` draws the board and graph.
- `app/game_importer.py` returns a python-chess Game. `app/analyzer.py` exposes `analyze(game, settings, progress, cancel)`. It runs an asyncio UCI session managed by `app/engine_manager.py`. The optional cancel argument is a threading Event.
- `app/models.py` stores settings, engine name, both FENs, move number, color, SAN, UCI, White scores, full PV move tuples, losses and classification. `app/metrics.py` computes scores and summaries.
- `python -m unittest -v` runs offline tests including real Stockfish integration, simulated archive responses and mock widget checks. A graphical session is needed for visual checks.

## Scope and licences

One game at a time, in memory. File imports rely on the supplied result to establish completion. No live play, variants, bulk PGNs, saved reports or coaching. The detail view displays up to ten plies of the best line. Future work includes tactical patterns, explanations, opening analysis and recurring weaknesses across games.

- [Stockfish](https://github.com/official-stockfish/Stockfish) is GPLv3. Keep its notices and [licence](https://github.com/official-stockfish/Stockfish/blob/master/Copying.txt) (locally `engine/stockfish/Copying.txt`). If distributing the binary, supply complete corresponding source for that exact build, including changes and build scripts, or provide compliant equivalent source access under section 6. Retain the release's network and data attributions.
- [python-chess](https://github.com/niklasf/python-chess/tree/v1.11.2) is GPLv3 or later. Review GPL compatibility and source obligations before distributing an application importing it.
- Piece glyphs come from the system [Noto Sans Symbols 2](https://github.com/notofonts/symbols) font by the Noto contributors, SIL Open Font License 1.1. No font files or third-party board images are bundled. Python uses the PSF licence and Tcl/Tk uses its permissive licence.

No project licence has been chosen.
