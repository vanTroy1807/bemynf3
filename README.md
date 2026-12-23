# Chess Review

A free desktop application for analysing completed chess games locally using Stockfish. Built with Python and Tkinter, Chess Review provides engine-based game analysis without subscriptions or paid APIs.

## Features

- Import completed Chess.com games via public game URLs or PGN.
- Analyse every position using Stockfish.
- View the best move and suggested continuation for each position.
- Calculate accuracy and Average Centipawn Loss (ACPL) for both players.
- Classify moves as Best, Excellent, Good, Inaccuracy, Mistake or Blunder.
- Interactive chessboard with move navigation, best-move arrows and an evaluation bar.
- Game evaluation graph and configurable analysis depth.
- Offline analysis of imported PGN games.

## Installation

### Requirements

- Python 3.12+
- Tkinter
- Stockfish
- python-chess

On Arch Linux:

```bash
sudo pacman -S python tk
```

Create a virtual environment and install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Download Stockfish from the [official website](https://stockfishchess.org/download/), extract it into the `engine/` directory and configure the executable path in `app/engine_manager.py`.

### Launch

```bash
source .venv/bin/activate
python main.py
```

## Usage

1. Import a PGN file, paste PGN text or enter a completed Chess.com game URL.
2. Select an analysis depth.
3. Click **Analyse Game**.
4. Navigate through the moves to review your performance and Stockfish's recommendations.

For Chess.com URL imports, provide either player's username and the UTC month in which the game was completed (YYYY/MM). If the public archive cannot retrieve the game, import its PGN instead.

### Analysis Settings

| Mode | Depth |
|---|---:|
| Quick | 12 |
| Standard | 16 |
| Deep | 20 |

Higher depths generally provide stronger analysis but require more processing time.

## Understanding the Metrics

### Position Evaluation

Stockfish expresses position evaluations in pawn units, where one unit corresponds to 100 centipawns.

- `+1.00` — Advantage for White.
- `0.00` — Approximately equal position.
- `-1.00` — Advantage for Black.
- `W M3` — White can force checkmate in three moves.

### Centipawn Loss (CPL)

The difference between the evaluation of the engine's best move and the move actually played, measured from the player's perspective.

For example, if the best move gives an evaluation of +1.50 and the played move gives +0.80, the centipawn loss is 70.

### Average Centipawn Loss (ACPL)

The average centipawn loss across a player's moves with numeric evaluations.

A lower ACPL generally indicates stronger and more consistent play. Forced mate evaluations are excluded from this calculation.

### Accuracy

A percentage-based measure of how closely a player's moves preserve their estimated winning chances compared to Stockfish's recommendations.

The application uses the [Lichess per-move accuracy methodology](https://lichess.org/page/accuracy) and calculates the arithmetic mean for each player.

Accuracy is an engine-based estimate and is not identical to Chess.com's accuracy score or Lichess's overall game accuracy.

### Move Classification

Moves are classified according to the loss in estimated winning chances.

| Classification | Winning chance loss |
|---|---:|
| Best | Engine's first choice |
| Excellent | ≤ 2 percentage points |
| Good | > 2 to 5 percentage points |
| Inaccuracy | > 5 to 10 percentage points |
| Mistake | > 10 to 20 percentage points |
| Blunder | > 20 percentage points |

## Project Structure

```text
.
├── app/
│   ├── analyzer.py
│   ├── board.py
│   ├── engine_manager.py
│   ├── game_importer.py
│   ├── metrics.py
│   ├── models.py
│   └── ui.py
├── engine/
├── tests/
├── main.py
└── requirements.txt
```

The analysis backend is independent of the graphical interface.

## Testing

```bash
python -m unittest -v
```

Tests cover game imports, analysis metrics, engine integration and error handling.

## Limitations

- Supports completed standard chess games only.
- Analysis quality depends on Stockfish's search depth.
- Chess.com imports depend on public archive availability.
- Reviews are stored in memory.

## Technologies

- Python
- Tkinter
- [Stockfish](https://github.com/official-stockfish/Stockfish)
- [python-chess](https://github.com/niklasf/python-chess)

## Licensing

Stockfish is licensed under GPLv3, and python-chess under GPLv3 or later. Their respective licensing requirements apply when redistributing the application and engine.

A project licence has not yet been selected.
