from concurrent.futures import CancelledError
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread
from time import monotonic
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from urllib.parse import unquote

import chess.pgn

from .analyzer import analyze
from .board import ACCENT, BG, MUTED, PANEL, TEXT, draw_board, draw_graph, score_text
from .game_importer import fetch_game, game_id, parse_pgn
from .metrics import LABELS, summary
from .models import Settings

DEPTHS = {"Quick · 12": 12, "Standard · 16": 16, "Deep · 20": 20}
COLORS = dict(zip(LABELS, ("#67e5b2", "#a6df92", "#a4d4fc", "#ffdf85", "#ffa865", "#ff818d")))


def theme(root):
    root.configure(bg=BG)
    root.option_add("*Font", "{Sans} 10")
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    style = ttk.Style()
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=TEXT, borderwidth=0)
    style.configure("TButton", background="#293647", padding=(9, 7))
    style.map("TButton", background=[("active", "#405168")], foreground=[("disabled", "#738194")])
    style.configure("Go.TButton", background=ACCENT, foreground=BG)
    style.map("Go.TButton", background=[("disabled", PANEL), ("active", "#92f5d6")])
    for name in ("TEntry", "TCombobox"):
        style.configure(name, fieldbackground=PANEL, padding=6, arrowcolor=TEXT, insertcolor=TEXT)
        style.map(name, fieldbackground=[("readonly", PANEL)], foreground=[("readonly", TEXT)])
    style.configure("Treeview", background=PANEL, fieldbackground=PANEL, rowheight=29)
    style.configure("Treeview.Heading", background="#293647", padding=5)
    style.map("Treeview", background=[("selected", "#345363")])
    style.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=PANEL)


class App:
    def __init__(self, root):
        self.root = root
        root.title("Chess Review  •  Local analysis")
        root.geometry("1320x900")
        root.minsize(1040, 700)
        theme(root)
        self.game = self.result = None
        self.boards, self.names, self.scores = [chess.Board()], [], []
        self.index = 0
        self.after_move = self.flip = self.busy = self.closing = False
        self.events = Queue()
        self.toolbar()
        bottom = ttk.Frame(root, padding=(16, 8))
        bottom.pack(side="bottom", fill="x")
        self.status = ttk.Label(bottom, foreground=MUTED)
        self.status.pack(side="left")
        self.progress = ttk.Progressbar(bottom, length=240)
        self.progress.pack(side="right")
        self.elapsed = ttk.Label(bottom)
        self.elapsed.pack(side="right", padx=14)
        body = ttk.Frame(root, padding=(16, 0))
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=6, minsize=430)
        body.columnconfigure(1, weight=4, minsize=530)
        body.rowconfigure(0, weight=1)
        left = ttk.Frame(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        right = ttk.Frame(body)
        right.grid(row=0, column=1, sticky="nsew")
        self.position = ttk.Label(left, font=("Sans", 11, "bold"))
        self.position.pack(pady=6)
        nav = ttk.Frame(left)
        nav.pack(side="bottom", pady=6)
        for label, command in (("First", lambda: self.go(0)), ("← Prev", lambda: self.step(-1)),
                               ("Next →", lambda: self.step(1)), ("Last", lambda: self.go(len(self.names))),
                               ("Flip", self.rotate)):
            ttk.Button(nav, text=label, width=6, command=command).pack(side="left", padx=2)
        self.toggle = ttk.Button(nav, text="After", width=7, command=self.toggle_view)
        self.toggle.pack(side="left", padx=2)
        self.canvas = tk.Canvas(left, bg=BG, highlightthickness=0, width=1, height=1)
        self.canvas.pack(expand=True, fill="both")
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.sidebar(right)
        self.load(None)
        root.protocol("WM_DELETE_WINDOW", self.close)
        for key, delta in (("<Left>", -1), ("<Right>", 1)):
            root.bind(key, lambda e, d=delta: self.step(d) if e.widget not in (self.url, self.depth) else None)

    def toolbar(self):
        bar = ttk.Frame(self.root, padding=14)
        bar.pack(fill="x")
        ttk.Label(bar, text="Chess Review", foreground=ACCENT,
                  font=("Sans", 15, "bold")).pack(side="left", padx=(0, 16))
        ttk.Label(bar, text="Chess.com", foreground=MUTED).pack(side="left")
        self.url = ttk.Entry(bar, width=14)
        self.url.pack(side="left", fill="x", expand=True, padx=6)
        self.url.bind("<Return>", lambda e: self.from_url())
        self.controls = []
        for text, command in (("Load URL", self.from_url), ("Import PGN", self.from_file),
                              ("Paste PGN", self.paste)):
            button = ttk.Button(bar, text=text, command=command, width=len(text))
            button.pack(side="left", padx=3)
            self.controls.append(button)
        self.depth = ttk.Combobox(bar, values=list(DEPTHS), state="readonly", width=14)
        self.depth.current(1)
        self.depth.pack(side="left", padx=6)
        self.run = ttk.Button(bar, text="Analyse Game", command=self.start, style="Go.TButton")
        self.run.pack(side="left")
        self.cancel_btn = ttk.Button(bar, text="Cancel", width=7, state="disabled", command=self.cancel)
        self.cancel_btn.pack(side="left", padx=(6, 0))

    def sidebar(self, right):
        self.meta = ttk.Label(right, foreground=MUTED, wraplength=510)
        self.meta.pack(anchor="w", pady=6)
        self.stats = ttk.Frame(right, padding=8)
        self.stats.pack(fill="x")
        self.stats.columnconfigure(0, weight=1)
        for col, name in enumerate(["Player", "Accuracy", "ACPL", "Moves"]):
            ttk.Label(self.stats, text=name, foreground=MUTED).grid(row=0, column=col, padx=6, sticky="w")
        self.players = []
        for row in (1, 2):
            labels = []
            for col in range(4):
                label = ttk.Label(self.stats, font=("Sans", 11, "bold"), width=19 if not col else 7,
                                  foreground=ACCENT if col == 1 else TEXT)
                label.grid(row=row, column=col, padx=6, pady=3, sticky="ew")
                labels.append(label)
            self.players.append(labels)
        counts = ttk.Frame(right)
        counts.pack(fill="x", pady=6)
        self.counts = []
        for col, name in enumerate(LABELS):
            counts.columnconfigure(col, weight=1)
            ttk.Label(counts, text=name, foreground=COLORS[name], font=("Sans", 9)).grid(row=0, column=col)
            label = ttk.Label(counts)
            label.grid(row=1, column=col)
            self.counts.append(label)
        ttk.Label(right, text="Counts W / B     •     White evaluation   ±6 pawns     •     M = mate",
                  foreground=MUTED, font=("Sans", 9)).pack(anchor="w", pady=4)
        self.graph = tk.Canvas(right, height=94, width=1, bg=PANEL, highlightthickness=0)
        self.graph.pack(fill="x", pady=(0, 10))
        self.graph.bind("<Configure>", lambda e: self.redraw())
        self.graph.bind("<Button-1>", lambda e: self.graph_jump(e.x))
        self.detail = tk.Label(right, bg=PANEL, fg=TEXT, justify="left", anchor="nw",
                               padx=12, pady=9, height=5, width=1, wraplength=495)
        self.detail.pack(side="bottom", fill="x", pady=(10, 0))
        table = ttk.Frame(right)
        table.pack(expand=True, fill="both")
        self.tree = ttk.Treeview(table, columns=("Move", "Played", "Best", "Class", "Eval W", "Loss cp"),
                                 show="headings", selectmode="browse", height=4)
        for name, width in zip(self.tree["columns"], (56, 77, 77, 110, 74, 70)):
            self.tree.heading(name, text=name)
            self.tree.column(name, width=width, anchor="center")
        for name, color in COLORS.items():
            self.tree.tag_configure(name, foreground=color)
        scroll = ttk.Scrollbar(table, command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.tree.pack(expand=True, fill="both")
        self.tree.bind("<<TreeviewSelect>>", self.selected)
        self.tree.bind("<ButtonRelease-1>", self.click_row)

    def click_row(self, event):
        row = self.tree.identify_row(event.y)
        if row:
            self.go(int(row))

    def selected(self, event):
        selection = self.tree.selection()
        if selection and int(selection[0]) != self.index:
            self.go(int(selection[0]))

    def from_file(self):
        path = filedialog.askopenfilename(filetypes=[("Chess PGN", "*.pgn"), ("All files", "*")])
        if path:
            self.import_text(lambda: Path(path).read_text(encoding="utf-8-sig"))

    def import_text(self, read):
        try:
            self.load(parse_pgn(read()))
            return True
        except (ValueError, OSError, IndexError) as exc:
            messagebox.showerror("PGN import", str(exc))
            return False

    def paste(self):
        dialog = tk.Toplevel(self.root, bg=BG)
        dialog.title("Paste one completed game")
        field = tk.Text(dialog, width=72, height=19, bg=PANEL, fg=TEXT, insertbackground=TEXT, wrap="word")
        field.pack(fill="both", expand=True, padx=12, pady=12)
        field.focus_set()
        ttk.Button(dialog, text="Import PGN", command=lambda: self.import_text(
            lambda: field.get("1.0", "end")) and dialog.destroy()).pack(pady=(0, 12))
        dialog.transient(self.root)
        dialog.grab_set()

    def from_url(self):
        if self.busy:
            return
        url = self.url.get().strip()
        try:
            game_id(url)
        except ValueError as exc:
            messagebox.showerror("Chess.com", f"{exc}\nYou can also import the game's PGN.")
            return
        user = simpledialog.askstring("Public archive", "Enter either player's Chess.com username")
        if user:
            month = simpledialog.askstring("Public archive", "Month the game ended in UTC (YYYY/MM)")
            if month:
                self.work(lambda: fetch_game(url, user.strip(), month.strip()), False)

    def load(self, game):
        self.game, self.result, self.scores = game, None, []
        self.boards = [game.board() if game else chess.Board()]
        self.names = []
        headers = game.headers if game else {}
        if game:
            for move in game.mainline_moves():
                board = self.boards[-1].copy(stack=False)
                number = str(board.fullmove_number) + ("." if board.turn else "...")
                self.names.append(f"{number} {board.san(move)}")
                board.push(move)
                self.boards.append(board)
        opening = headers.get("Opening") or unquote(headers.get("ECOUrl", "").split("/")[-1]).replace("-", " ")
        self.meta.configure(text="   •   ".join(filter(None, (headers.get("Result"), headers.get("Date"),
                            headers.get("TimeControl"), opening or headers.get("ECO")))) or "Game overview")
        self.progress.configure(maximum=len(self.boards), value=0)
        self.elapsed.configure(text="")
        self.status.configure(text="Ready to analyse" if game else "Import a completed PGN or load a Chess.com game.")
        self.run.configure(state="normal" if game else "disabled")
        self.populate()
        self.go(0)

    def populate(self):
        moves = self.result.moves if self.result else []
        counts = []
        for side, labels in zip(("White", "Black"), self.players):
            white = side == "White"
            headers = self.game.headers if self.game else {}
            rating = headers.get(side+"Elo", "")
            name = f"{side[0]}  {headers.get(side, side)} {rating}"
            accuracy, acpl, totals = summary(moves, white)
            counts.append(totals)
            values = (name, f"{accuracy:.1f}%" if accuracy is not None else "—",
                      f"{acpl:.1f}" if acpl is not None else "—",
                      sum(b.turn == white for b in self.boards[:-1]))
            for label, value in zip(labels, values):
                label.configure(text=value)
        for key, label in zip(LABELS, self.counts):
            label.configure(text=f"{counts[0][key]} / {counts[1][key]}" if moves else "—")
        self.tree.delete(*self.tree.get_children())
        for i, name in enumerate(self.names):
            row = name.split()
            tags = ()
            if moves:
                m = moves[i]
                row.extend([m.best.san, m.classification, score_text(m.actual.score),
                            m.cp_loss if m.cp_loss is not None else "—"])
                tags = (m.classification,)
            self.tree.insert("", "end", iid=str(i), values=row, tags=tags)

    def go(self, index):
        index = max(0, min(index, len(self.names)))
        self.after_move = bool(self.names) and index == len(self.names)
        self.index = index - int(self.after_move)
        if self.names:
            self.tree.selection_set(str(self.index))
            self.tree.focus(str(self.index))
            self.tree.see(str(self.index))
        self.redraw()

    def step(self, delta):
        self.go(self.index + self.after_move + delta)

    def graph_jump(self, x):
        self.go(round((x-32)*len(self.names)/max(1, self.graph.winfo_width()-42)))

    def rotate(self):
        self.flip = not self.flip
        self.redraw()

    def toggle_view(self):
        if self.names:
            self.after_move = not self.after_move
            self.redraw()

    def redraw(self):
        i = self.index
        pos = i + self.after_move
        score = self.scores[pos] if self.scores else None
        review = self.result.moves[i] if self.result else None
        move = self.boards[i+1].peek() if self.names else None
        arrow = review.best.pv[0] if review and not self.after_move else None
        draw_board(self.canvas, self.boards[pos], self.flip, move, arrow, score)
        draw_graph(self.graph, self.scores, pos)
        title = ("After " if self.after_move else "Before ") + self.names[i] if self.names else "Start position"
        self.position.configure(text=f"{title}     •     White eval  {score_text(score)}")
        self.toggle.configure(text="Before" if self.after_move else "After")
        detail = "Select a move to review its starting position.\nGold squares show the played move. Blue arrows show the engine choice."
        if review:
            loss = f"{review.cp_loss} cp" if review.cp_loss is not None else "mate comparison"
            pv = self.boards[i].variation_san(review.best.pv[:10])
            detail = (f"{self.names[i]}   ·   {review.classification}      Loss   {loss}  /  {review.chance_loss:.1f} pp\n"
                      f"Played   {review.actual.san}  ({score_text(review.actual.score)})      "
                      f"Best   {review.best.san}  ({score_text(review.best.score)})\n"
                      f"Best line from before the move\n{pv}")
        self.detail.configure(text=detail)

    def start(self):
        settings = Settings(depth=DEPTHS[self.depth.get()])
        self.work(lambda: analyze(self.game, settings, lambda n: self.events.put(("progress", n)), self.stop), True)

    def work(self, job, analysis):
        self.busy = True
        self.analysing = analysis
        self.stop = Event()
        self.started = monotonic()
        self.progress.configure(value=0)
        self.status.configure(text=f"Starting Stockfish  ·  0 / {len(self.boards)} positions" if analysis
                              else "Loading public archive…")
        for widget in [*self.controls, self.run, self.depth, self.url]:
            widget.state(["disabled"])
        if analysis:
            self.cancel_btn.state(["!disabled"])

        def worker():
            try:
                self.events.put(("done", job()))
            except CancelledError:
                self.events.put(("cancelled", None))
            except Exception as exc:
                self.events.put(("error", str(exc) or type(exc).__name__))

        Thread(target=worker, daemon=not analysis).start()
        self.root.after(80, self.poll)

    def poll(self):
        self.elapsed.configure(text=f"{monotonic()-self.started:.1f} s")
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind != "progress":
                    break
                self.progress.configure(value=value)
                self.status.configure(text=f"Analysing  ·  {value} / {len(self.boards)} positions")
        except Empty:
            self.root.after(80, self.poll)
            return
        self.busy = False
        if self.closing:
            self.root.destroy()
            return
        for widget in [*self.controls, self.depth, self.url]:
            widget.state(["!disabled"])
        self.run.configure(state="normal" if self.game else "disabled")
        self.cancel_btn.state(["disabled"])
        if self.stop.is_set() or kind == "cancelled":
            self.status.configure(text="Cancelled  ·  previous review retained")
        elif kind == "error":
            self.status.configure(text="Could not complete operation")
            messagebox.showerror("Chess Review", value)
        elif isinstance(value, chess.pgn.Game):
            self.load(value)
        else:
            self.result = value
            self.scores = [m.best.score for m in value.moves] + [value.final]
            self.populate()
            self.tree.selection_set(str(self.index))
            self.tree.see(str(self.index))
            self.redraw()
            self.status.configure(text=f"{value.engine}   ·   Depth {value.settings.depth}   ·   "
                                  f"{len(self.boards)} / {len(self.boards)} positions   ·   Local accuracy")

    def cancel(self):
        self.stop.set()
        self.cancel_btn.state(["disabled"])
        self.status.configure(text="Stopping…")

    def close(self):
        if self.busy and self.analysing:
            self.closing = True
            self.cancel()
        else:
            self.root.destroy()
