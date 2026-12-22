from dataclasses import dataclass
import chess
from chess.engine import Score


@dataclass(frozen=True)
class Settings:
    depth: int = 16
    threads: int = 4
    hash_mb: int = 256


@dataclass(frozen=True)
class Line:
    score: Score  # White perspective
    pv: tuple[chess.Move, ...]
    san: str

    @property
    def uci(self):
        return self.pv[0].uci()


@dataclass(frozen=True)
class Review:
    number: int
    color: chess.Color
    before: str
    after: str
    best: Line
    actual: Line
    cp_loss: int | None
    chance_loss: float
    accuracy: float
    classification: str


@dataclass(frozen=True)
class Analysis:
    settings: Settings
    engine: str
    moves: list[Review]
    final: Score
