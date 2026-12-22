import tkinter as tk
import chess
from .metrics import chances

BG = "#11161e"
PANEL = "#1b2330"
TEXT = "#edf2f7"
MUTED = "#acbbcc"
ACCENT = "#62dfba"


def score_text(score):
    if score is None:
        return "—"
    if score.is_mate():
        side = "W" if chances(score) else "B"
        return f"{side} M{abs(score.mate())}" if score.mate() else f"{side} wins"
    return f"{score.score()/100:+.2f}"


def draw_board(canvas, board, flip, played, best, score):
    canvas.delete("all")
    w, h = canvas.winfo_width(), canvas.winfo_height()
    size = min(w - 60, h - 26) // 8
    if size < 5:
        return
    left, top = (w - size*8)//2 + 23, (h - size*8)//2 - 10
    bottom = top + size*8

    def center(square):
        file, rank = chess.square_file(square), chess.square_rank(square)
        col, row = (7-file, rank) if flip else (file, 7-rank)
        return left + (col+.5)*size, top + (row+.5)*size

    white = chances(score)/100 if score is not None else .5
    split = top + size*8*(white if flip else 1-white)
    light, dark = "#f5f6f1", "#39465b"
    canvas.create_rectangle(left-49, top, left-33, split, fill=light if flip else dark, width=0)
    canvas.create_rectangle(left-49, split, left-33, bottom, fill=dark if flip else light, width=0)
    for sq in chess.SQUARES:
        x, y = center(sq)
        pale = (chess.square_file(sq) + chess.square_rank(sq)) % 2
        fill = "#dfebdf" if pale else "#73968e"
        if played and sq in (played.from_square, played.to_square):
            fill = "#f6d986" if pale else "#dcad56"
        r = size/2
        canvas.create_rectangle(x-r, y-r, x+r, y+r, fill=fill, width=0)
        if x == left+r:
            canvas.create_text(left-16, y, text=chess.square_name(sq)[1], fill=MUTED)
        if y == bottom-r:
            canvas.create_text(x, bottom+13, text=chess.square_name(sq)[0], fill=MUTED)
        piece = board.piece_at(sq)
        if piece:
            font = ("Noto Sans Symbols 2", -int(size*.75))
            glyph = piece.unicode_symbol(invert_color=piece.color)
            canvas.create_text(x, y, text=glyph, font=font, fill="#fffdfa" if piece.color else "#121722")
            if piece.color:
                canvas.create_text(x, y, text=piece.unicode_symbol(), font=font, fill="#121722")
    if best:
        canvas.create_line(*center(best.from_square), *center(best.to_square),
                           width=max(3, size//12), fill="#1763d5", arrow=tk.LAST,
                           arrowshape=(size*.22, size*.29, size*.14))


def draw_graph(canvas, scores, position):
    canvas.delete("all")
    w, h = canvas.winfo_width(), canvas.winfo_height()
    if not scores or w < 50:
        return
    mid = h/2
    dx = (w-42)/(len(scores)-1)
    canvas.create_text(14, 13, text="W", fill=TEXT)
    canvas.create_text(14, h-13, text="B", fill=MUTED)
    canvas.create_line(28, mid, w, mid, fill="#56657a")
    points = []
    for i, score in enumerate(scores):
        x = 32 + i*dx
        if score.is_mate():
            y = 10 if chances(score) else h-10
            canvas.create_text(x, y, text="M", fill="#ffcb74", font=("Sans", 9, "bold"))
            points = []
        else:
            y = mid - max(-1, min(1, score.score()/600))*(mid-6)
            canvas.create_line(x, mid, x, y, width=max(1, dx), fill="#dae6ed" if y<mid else "#8391b1")
            if points:
                canvas.create_line(*points, x, y, fill=ACCENT, width=2)
            points = [x, y]
    x = 32 + position*dx
    canvas.create_line(x, 0, x, h, fill="#ffcb74", width=2)
