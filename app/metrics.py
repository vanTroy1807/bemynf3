from collections import Counter
from math import exp
from statistics import mean

from chess.engine import Cp

from .models import Review

THRESHOLDS = ((2, "Excellent"), (5, "Good"), (10, "Inaccuracy"), (20, "Mistake"))
LABELS = ["Best", *(name for _, name in THRESHOLDS), "Blunder"]


def chances(score):
    if score.is_mate():
        return 100.0 if score > Cp(0) else 0.0
    return 100 / (1 + exp(-0.00368208 * score.score()))


def compare(number, color, before, after, best, actual):
    a, b = (line.score if color else -line.score for line in (best, actual))
    cp = None if a.is_mate() or b.is_mate() else max(0, a.score() - b.score())
    loss = max(0.0, chances(a) - chances(b))
    accuracy = min(100, max(0, 103.1668 * exp(-0.04354 * loss) - 3.1669)) if loss else 100
    label = "Best" if best.uci == actual.uci else next(
        (name for limit, name in THRESHOLDS if loss <= limit), "Blunder")
    return Review(number, color, before, after, best, actual, cp, loss, accuracy, label)


def summary(moves, color):
    played = [m for m in moves if m.color == color]
    losses = [m.cp_loss for m in played if m.cp_loss is not None]
    return (mean(m.accuracy for m in played) if played else None,
            mean(losses) if losses else None, Counter(m.classification for m in played))
