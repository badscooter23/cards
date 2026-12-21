"""A native SoloDeck table with high-resolution card artwork."""

import argparse
import random
from dataclasses import dataclass
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import List, Optional, Sequence, Tuple, Union

from cards import Card
from PIL import ImageTk

from .artwork import ArtworkError, CardArtwork
from .klondike import IllegalMoveError, Klondike
from .layout import CARD_SIZES, Hit, Pile, Rect, SlotLayout, TableLayout, hit_test
from .results import animations_enabled, duration, show_statistics, victory_lines
from .session import SoloDeck

Game = Union[Klondike, SoloDeck]

FELT = "#124c42"
HEADER = "#102f2b"
GOLD = "#e4c58b"
CREAM = "#f8f4e9"
SUITS = {1: "♠", 2: "♥", 3: "♦", 4: "♣"}
FONT = "DejaVu Sans"


def choose_action(root, title, detail, choices):
    """A modal with explicit action names. Escape and window close cancel."""
    dialog = tk.Toplevel(root, bg=HEADER, padx=24, pady=22)
    dialog.withdraw()
    dialog.title("SoloDeck")
    dialog.resizable(False, False)
    if root.winfo_viewable():
        dialog.transient(root)
    tk.Label(dialog, text=title, bg=HEADER, fg=GOLD, font=(FONT, 16, "bold")).pack(anchor="w")
    tk.Label(dialog, text=detail, bg=HEADER, fg=CREAM, justify="left", wraplength=450,
             font=(FONT, 10)).pack(anchor="w", pady=(10, 20))
    buttons = tk.Frame(dialog, bg=HEADER)
    buttons.pack(fill="x")
    result = None

    def select(key):
        nonlocal result
        result = key
        dialog.destroy()

    first = None
    for key, label in choices:
        button = tk.Button(buttons, text=label, bg=GOLD if first is None else "#285447",
                           fg=HEADER if first is None else CREAM, padx=11, pady=8,
                           font=(FONT, 10, "bold"), relief="flat", cursor="hand2",
                           command=lambda action=key: select(action))
        button.pack(side="left", padx=(0, 8))
        first = first or button
    dialog.bind("<Escape>", lambda event: select(None))
    dialog.update_idletasks()
    if root.winfo_viewable():
        x = root.winfo_rootx() + (root.winfo_width() - dialog.winfo_reqwidth()) // 2
        y = root.winfo_rooty() + (root.winfo_height() - dialog.winfo_reqheight()) // 2
    else:
        x = (root.winfo_screenwidth() - dialog.winfo_reqwidth()) // 2
        y = (root.winfo_screenheight() - dialog.winfo_reqheight()) // 2
    dialog.geometry(f"+{max(0, x)}+{max(0, y)}")
    dialog.deiconify()
    dialog.wait_visibility()
    dialog.grab_set()
    first.focus_set()
    root.wait_window(dialog)
    return result


def start_session(root, session, requested_id=None, seed=None):
    saved = session.checkpoint()
    if not saved:
        session.new_game(requested_id or "klondike-1", seed)
        return True
    if "error" in saved:
        title = "Saved game unavailable"
        detail = saved["error"] + "\nStarting a new game will delete this save."
        choices = [(None, "Exit"), ("new", "New Game")]
    else:
        title = f"Resume {saved['title']}?"
        detail = (f"Deal #{saved['seed']}   ·   {saved['moves']} moves   ·   "
                  f"{duration(saved['elapsed'])} played\n"
                  "Resume with your undo history or start a fresh game.")
        choices = [("resume", "Resume"), ("new", "New Game"), (None, "Exit")]
    while True:
        action = choose_action(root, title, detail, choices)
        if action is None:
            return False
        if action == "resume":
            session.resume()
            return True
        warning = "Discard the saved game and start fresh?"
        if saved.get("active"):
            warning += " The saved attempt will count as abandoned."
        if messagebox.askokcancel("New Game", warning, parent=root):
            session.new_game(requested_id or saved.get("game_id", "klondike-1"),
                             seed, discard_saved=True)
            return True


def moving_cards(game: Game, source: Hit) -> Tuple[Card, ...]:
    pile = source.pile
    if pile.kind == "tableau":
        visible = game.visible_column(pile.index)
        if not 1 <= source.count <= len(visible):
            raise IllegalMoveError("select only face-up cards")
        return visible[-source.count:]
    if pile.kind == "cell" and isinstance(game, SoloDeck):
        card = game.cells[pile.index]
        if card:
            return (card,)
    if pile.kind == "waste" and game.waste:
        return (game.waste[-1],)
    if pile.kind == "foundation" and game.foundations[pile.index - 1]:
        return (game.foundations[pile.index - 1][-1],)
    raise IllegalMoveError("there is no card to move")


def apply_move(game: Game, source: Hit, target: Pile) -> None:
    """Translate a GUI drop into a validated engine action."""
    if isinstance(game, SoloDeck):
        game.move(source, target)
        return
    cards = moving_cards(game, source)
    origin = source.pile
    if target == origin:
        raise IllegalMoveError("choose a different pile")
    if target.kind == "foundation":
        if len(cards) != 1 or origin.kind == "foundation":
            raise IllegalMoveError("move one exposed card to a foundation")
        if cards[0].suit != target.index:
            raise IllegalMoveError("choose the foundation matching the card's suit")
        if origin.kind == "waste":
            game.waste_to_foundation()
        else:
            game.tableau_to_foundation(origin.index)
    elif target.kind == "tableau":
        if origin.kind == "tableau":
            game.move_tableau(origin.index, target.index, source.count)
        elif origin.kind == "waste":
            game.waste_to_tableau(target.index)
        elif origin.kind == "foundation":
            game.foundation_to_tableau(origin.index, target.index)
    else:
        raise IllegalMoveError("drop onto a tableau column or foundation")


class CardPainter:
    """Scale selected card artwork with antialiasing and cache Tk images."""

    def __init__(self, canvas: tk.Canvas, artwork: Optional[CardArtwork] = None) -> None:
        self.canvas = canvas
        self._size: Optional[Tuple[int, int]] = None
        self._images = {}
        self.artwork = artwork if artwork is not None else CardArtwork()

    def set_artwork(self, artwork: CardArtwork) -> None:
        self.artwork = artwork
        self._images.clear()

    def rounded(self, rect: Rect, radius: float, *, fill: str, outline: str,
                width: float = 1, tag: str = "table") -> None:
        x, y, w, h = rect.x, rect.y, rect.width, rect.height
        r = min(radius, w / 2, h / 2)
        points = (x+r, y, x+w-r, y, x+w, y, x+w, y+r, x+w, y+h-r,
                  x+w, y+h, x+w-r, y+h, x+r, y+h, x, y+h,
                  x, y+h-r, x, y+r, x, y)
        self.canvas.create_polygon(points, smooth=True, splinesteps=18, fill=fill,
                                   outline=outline, width=width, tags=tag)

    def text(self, x: float, y: float, text: str, size: int, color: str,
             tag: str, **kwargs) -> None:
        self.canvas.create_text(x, y, text=text, fill=color,
                                font=(FONT, max(8, size), "bold"), tags=tag, **kwargs)

    def slot(self, rect: Rect, symbol: str = "", tag: str = "table") -> None:
        self.rounded(rect, 8, fill="#174f45", outline="#638c77", width=2, tag=tag)
        if symbol:
            self.text(rect.x + rect.width/2, rect.y + rect.height/2, symbol,
                      int(rect.width * .34), "#7fa495", tag)

    def _draw_art(self, name: str, rect: Rect, tag: str, face: bool) -> None:
        size = (max(1, round(rect.width)), max(1, round(rect.height)))
        if self._size != size:
            self._images.clear()
            self._size = size
        if name not in self._images:
            scaled = self.artwork.scaled(name, size)
            self._images[name] = ImageTk.PhotoImage(scaled, master=self.canvas)
        shadow = Rect(rect.x + 2, rect.y + 4, rect.width, rect.height)
        self.rounded(shadow, 8, fill="#0a382e", outline="", tag=tag)
        # Keep PhotoImage objects alive while their canvas items are displayed.
        kind = "card-face" if face else "card-back"
        self.canvas.create_image(rect.x, rect.y, anchor="nw", image=self._images[name],
                                 tags=(tag, kind, f"card-{name}"))

    def back(self, rect: Rect, tag: str = "table") -> None:
        self._draw_art("back", rect, tag, face=False)

    def face(self, card: Card, rect: Rect, tag: str = "table") -> None:
        self._draw_art(card.code, rect, tag, face=True)


@dataclass
class _Drag:
    source: Hit
    cards: Tuple[Card, ...]
    x: float
    y: float
    start_x: float
    start_y: float


class SolitaireWindow:
    """Interactive desktop GUI. Game mutations always go through the engine."""

    def __init__(self, root: tk.Tk, game: Game,
                 artwork: Optional[CardArtwork] = None, card_size: str = "standard",
                 animations: bool = True) -> None:
        self.root = root
        self.game = game
        # A caller can still embed the original Python Klondike model.
        self.session = game if isinstance(game, SoloDeck) else None
        self._blocked_notice = False
        self.selection = None
        self.finishing = False
        self.motion = tk.BooleanVar(master=root, value=animations)
        self.win_title = ""
        self._confetti_timer = None
        self._clock_timer = None
        self._scroll_timer = None
        self.drag: Optional[_Drag] = None
        self.hits: List[Hit] = []
        self.artwork = artwork if artwork is not None else CardArtwork()
        self.card_size = tk.StringVar(master=root, value=card_size)
        root.title("SoloDeck")
        root.geometry("1200x880")
        root.minsize(800, 620)
        root.configure(bg=HEADER)

        toolbar = tk.Frame(root, bg=HEADER, padx=20, pady=14)
        toolbar.pack(fill="x")
        title = tk.Frame(toolbar, bg=HEADER)
        title.pack(side="left")
        tk.Label(title, text="♠  SoloDeck", bg=HEADER, fg=GOLD,
                 font=(FONT, 18, "bold")).pack(anchor="w")
        tagline = tk.Label(title, text="A LITTLE TIME FOR YOURSELF", bg=HEADER, fg="#b4cabc",
                           font=(FONT, 8))
        tagline.pack(anchor="w")
        controls = tk.Frame(toolbar, bg=HEADER)
        controls.pack(side="right")
        self.games = self.session.games if self.session else {
            "klondike-1": "Klondike · Draw 1", "klondike-3": "Klondike · Draw 3"}
        self.mode = tk.StringVar(master=root, value=self.games[self._game_id()])
        self.selector = tk.Menubutton(controls, textvariable=self.mode, bg="#285447",
                                      fg=CREAM, activebackground="#396c5c",
                                      activeforeground=CREAM, indicatoron=True,
                                      padx=10, pady=8, font=(FONT, 10), cursor="hand2")
        choices = tk.Menu(self.selector, tearoff=False)
        self.selector.configure(menu=choices)
        for game_id, name in self.games.items():
            choices.add_command(label=name, command=lambda key=game_id: self.new_game(key))
        self.selector.pack(side="left", padx=4)
        self.deal_button = self._button(controls, "New Game", self.new_game)
        self.deal_button.pack(side="left", padx=4)
        self.undo_button = self._button(controls, "Undo", self.undo)
        self.undo_button.pack(side="left", padx=4)
        if self.session:
            self._button(controls, "Rules", self.rules).pack(side="left", padx=4)
            self._button(controls, "Statistics", self.statistics).pack(side="left", padx=4)
        appearance = tk.Menubutton(controls, text="Appearance ▾", bg="#285447", fg=CREAM,
                                   activebackground="#396c5c", activeforeground=CREAM,
                                   relief="flat", bd=0, padx=12, pady=8,
                                   font=(FONT, 10, "bold"), cursor="hand2")
        appearance.pack(side="left", padx=4)
        self.exit_button = self._button(controls, "Exit", self.request_exit)
        self.exit_button.configure(bg="#285447", fg=CREAM)
        self.exit_button.pack(side="left", padx=4)
        menu = tk.Menu(appearance, tearoff=False)
        appearance.configure(menu=menu)
        menu.add_command(label="Choose card artwork folder…", command=self.choose_deck)
        menu.add_command(label="Choose card back…", command=self.choose_back)
        menu.add_command(label="Use deck's back", command=self.use_deck_back)
        menu.add_command(label="Restore default artwork", command=self.restore_artwork)
        menu.add_separator()
        size_menu = tk.Menu(menu, tearoff=False)
        for size in CARD_SIZES:
            size_menu.add_radiobutton(label=size.title(), value=size, variable=self.card_size,
                                      command=self._size_changed)
        menu.add_cascade(label="Card size", menu=size_menu)
        menu.add_checkbutton(label="Animations", variable=self.motion)
        # Leave room for the controls on small displays and at high font scaling.
        def fit_toolbar(event):
            compact = event.width < 980
            for widget in controls.winfo_children():
                widget.configure(padx=5 if compact else 12, font=(FONT, 9 if compact else 10, "bold"))
            if event.width < controls.winfo_reqwidth() + tagline.winfo_reqwidth() + 56:
                title.pack_forget()
            elif not title.winfo_manager():
                title.pack(side="left")
        toolbar.bind("<Configure>", fit_toolbar)
        table = tk.Frame(root, bg=FELT)
        table.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(table, bg=FELT, bd=0, highlightthickness=0,
                                yscrollincrement=24)
        scrollbar = tk.Scrollbar(table, orient="vertical", command=self.canvas.yview)
        scrollbar.pack(side="right", fill="y")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.painter = CardPainter(self.canvas, self.artwork)
        footer = tk.Frame(root, bg=HEADER, padx=20, pady=10)
        footer.pack(fill="x")
        self.status = tk.StringVar(value=self._prompt())
        self.stats = tk.StringVar()
        tk.Label(footer, textvariable=self.status, bg=HEADER, fg=CREAM,
                 font=(FONT, 10), anchor="w").pack(side="left", fill="x", expand=True)
        tk.Label(footer, textvariable=self.stats, bg=HEADER, fg=GOLD,
                 font=(FONT, 10, "bold")).pack(side="right")

        self.canvas.bind("<Configure>", self._resize)
        self.canvas.bind("<Button-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Double-Button-1>", self._double)
        self.canvas.bind("<Motion>", self._hover)
        self.canvas.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<Button-4>", lambda event: self.canvas.yview_scroll(-2, "units"))
        self.canvas.bind("<Button-5>", lambda event: self.canvas.yview_scroll(2, "units"))
        root.bind("<Control-z>", lambda event: self.undo())
        if root.tk.call("tk", "windowingsystem") == "aqua":
            root.bind("<Command-z>", lambda event: self.undo())
        root.bind("<Escape>", lambda event: self._cancel_drag())
        root.protocol("WM_DELETE_WINDOW", self.request_exit)
        self.render()
        if self.session:
            self._tick()
            self._check_finish()

    def rules(self):
        messagebox.showinfo(self.mode.get(), self.session.description, parent=self.root)

    def _prompt(self):
        if self.session:
            if self.session.game_id == "yukon" and self.session.blocked:
                return "No legal moves left in Yukon."
            if self.session.blocked:
                return "No plays left. Undo a move or start a new deal."
            if self.session.layout == "tripeaks":
                return "Choose one rank above or below the waste, or draw."
            if self.session.layout == "pyramid":
                return "Pair exposed cards to make 13. Kings clear alone."
            if self.session.layout == "spider":
                return "Build suited runs from king to ace. Click the stock to deal."
            if self.session.game_id == "yukon":
                return "Drag any face-up card and the cards below it."
        return "Drag cards between columns or onto their foundations."

    def _game_id(self):
        return self.session.game_id if self.session else f"klondike-{self.game.draw_count}"

    def _update_stats(self):
        if self.session:
            p = self.session.progress
            progress = f"{p['done']} / {p['total']} {p['unit']}"
        else:
            progress = f"{sum(map(len, self.game.foundations))} / 52"
        text = f"{progress}   ·   {self.game.moves} moves"
        if self.session:
            text += "   ·   " + duration(self.session.elapsed)
        self.stats.set(text)

    def _tick(self):
        self._update_stats()
        self._clock_timer = self.root.after(1000, self._tick)

    def statistics(self):
        try:
            show_statistics(self.root, self.session.statistics())
        except (IllegalMoveError, RuntimeError) as error:
            messagebox.showerror("Statistics", str(error), parent=self.root)

    def request_exit(self):
        if self.finishing:
            self.status.set("Finishing the game. Please wait before exiting.")
            return
        if not self.session or self.game.won:
            self.close()
            return
        detail = f"{self.mode.get()}   ·   {self.game.moves} moves   ·   {duration(self.game.elapsed)} played"
        detail += "\nSave to continue this deal next time."
        if self.game.active:
            detail += " Exiting without saving counts as an abandonment."
        action = choose_action(self.root, "Exit SoloDeck?", detail, [
            ("save", "Save & Exit"), ("discard", "Exit Without Saving"), (None, "Cancel")])
        if action:
            self.close(save=action == "save")

    def close(self, save=False):
        if self.session:
            try:
                if save:
                    self.session.save_exit()
                else:
                    self.session.close()
            except (IllegalMoveError, RuntimeError) as error:
                messagebox.showerror("Could not exit", str(error), parent=self.root)
                return
        if self._clock_timer:
            self.root.after_cancel(self._clock_timer)
        if self._scroll_timer:
            self.root.after_cancel(self._scroll_timer)
        if self._confetti_timer:
            self.root.after_cancel(self._confetti_timer)
        self.root.destroy()

    def set_artwork(self, artwork: CardArtwork) -> None:
        """Switch the images without changing the deal or its move history."""
        self.drag = None
        self.artwork = artwork
        self.painter.set_artwork(artwork)
        if artwork.custom_faces or artwork.custom_back:
            back = "custom back" if artwork.custom_back else "default back"
            self.status.set(f"Artwork: {artwork.custom_faces} custom faces, {back}.")
        else:
            self.status.set("Restored the classic deck.")
        self.render()

    def _select_artwork(self, deck_dir, back_file) -> None:
        try:
            self.set_artwork(CardArtwork(deck_dir, back_file))
        except ArtworkError as error:
            messagebox.showerror("Card artwork", str(error), parent=self.root)

    def choose_deck(self) -> None:
        directory = filedialog.askdirectory(
            parent=self.root, title="Choose a folder of card images",
            initialdir=str(self.artwork.deck_dir) if self.artwork.deck_dir else ".",
            mustexist=True,
        )
        if directory:
            self._select_artwork(directory, self.artwork.back_file)

    def choose_back(self) -> None:
        filename = filedialog.askopenfilename(
            parent=self.root, title="Choose an image for the card back",
            filetypes=[("Image files", "*.png *.jpg *.jpeg *.webp"), ("All files", "*")],
        )
        if filename:
            self._select_artwork(self.artwork.deck_dir, filename)

    def use_deck_back(self) -> None:
        self._select_artwork(self.artwork.deck_dir, None)

    def restore_artwork(self) -> None:
        self.set_artwork(CardArtwork())

    def _size_changed(self) -> None:
        self.drag = None
        self.status.set(f"{self.card_size.get().title()} card size.")
        self.render()

    @staticmethod
    def _button(parent: tk.Widget, text: str, command) -> tk.Button:
        return tk.Button(parent, text=text, command=command, bg="#e1c48c", fg=HEADER,
                         activebackground="#f6dfa9", activeforeground=HEADER,
                         relief="flat", bd=0, padx=14, pady=8, font=(FONT, 10, "bold"),
                         cursor="hand2")

    def new_game(self, game_id=None) -> None:
        if self.finishing:
            return
        game_id = game_id or self._game_id()
        if self.session:
            if self.session.active and not self.session.won and not messagebox.askokcancel(
                    "New Game", "Start a fresh deal? This attempt will be recorded as abandoned.",
                    parent=self.root):
                return
            try:
                self.session.new_game(game_id)
            except (IllegalMoveError, RuntimeError) as error:
                self.status.set(str(error))
                return
        else:
            self.game = Klondike(draw_count=3 if game_id == "klondike-3" else 1)
        if self._confetti_timer:
            self.root.after_cancel(self._confetti_timer)
            self._confetti_timer = None
        self.mode.set(self.games[game_id])
        self._blocked_notice = False
        self.drag = None
        self.selection = None
        self.status.set(self._prompt())
        self.canvas.yview_moveto(0)
        self.render()
        self._check_finish()

    def undo(self) -> None:
        self.selection = None
        if self.finishing or self.game.won or not self.game.moves:
            return
        self.drag = None
        try:
            self.game.undo()
            self.status.set(self._prompt())
        except (IllegalMoveError, RuntimeError) as error:
            self.status.set(str(error))
        self.render()
        self._check_finish()

    def _resize(self, event: tk.Event) -> None:
        self.drag = None
        self.render()

    def _label(self, rect: Rect, label: str) -> None:
        self.canvas.create_text(rect.x + rect.width/2, rect.y - 15, text=label,
                                fill="#c1d8cb", font=(FONT, 9 if rect.width >= 85 else 7, "bold"))

    def render(self) -> None:
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if width <= 1 or height <= 1:
            width, height = 1080, 650
        game = self.game
        if self.session and game.slots:
            layout = SlotLayout(width, height, game.slots, self.card_size.get())
        else:
            layout = TableLayout(width, height, tuple(map(len, game.tableau)),
                                 game.face_down, self.card_size.get(),
                                 cells=len(game.cells) if self.session else 0,
                                 foundations=len(game.foundations), fit_opening=self._game_id() == "yukon")
        self.layout = layout
        self.canvas.delete("all")
        self.canvas.configure(scrollregion=(0, 0, width, layout.height))
        self.hits = []
        dragged = self.drag.source if self.drag else None

        if self.session and game.slots:
            self._render_slots(layout)
        elif self.session and game.stock_action == "deal":
            self._render_spider(layout)
        elif not self.session or game.stock_action == "draw":
            self._render_stock(layout, dragged)
        else:
            for index, card in enumerate(game.cells):
                rect = layout.cell(index)
                pile = Pile("cell", index)
                self._label(rect, f"FREE CELL {index + 1}")
                self.painter.slot(rect, "○")
                if card and not (dragged and dragged.pile == pile):
                    self.painter.face(card, rect)
                    self.hits.append(Hit(pile, rect))

        if game.tableau:
            self._render_columns(layout, dragged, width)

        self._update_stats()
        self._update_controls()
        if game.won:
            self._show_win(width, height)

    def _render_columns(self, layout, dragged, width):
        game = self.game
        for suit, foundation in enumerate(game.foundations, 1):
            rect = layout.foundation(suit)
            self._label(rect, f"{SUITS[suit]}  " + ("SPADES", "HEARTS", "DIAMONDS", "CLUBS")[suit-1])
            self.painter.slot(rect, SUITS[suit])
            if dragged and dragged.pile == Pile("foundation", suit):
                foundation = foundation[:-1]
            if foundation:
                self.painter.face(foundation[-1], rect)
                if not self.session or game.foundation_returns:
                    self.hits.append(Hit(Pile("foundation", suit), rect))

        self.canvas.create_line(layout.left, layout.tableau_y - 26,
                                width-layout.left, layout.tableau_y-26, fill="#387263")
        if self.session:
            self.canvas.create_text(width/2, layout.tableau_y - 38,
                                    text=f"Deal #{self.session.seed}", fill="#d2ded0",
                                    font=(FONT, 9))
        for column, cards in enumerate(game.tableau):
            rect = layout.tableau(column)
            self._label(rect, str(column+1))
            self.painter.slot(rect)
            hidden = game.face_down[column]
            if dragged and dragged.pile == Pile("tableau", column):
                cards = cards[:-dragged.count]
            for row, card in enumerate(cards):
                rect = layout.tableau(column, row)
                if row < hidden:
                    self.painter.back(rect)
                else:
                    self.painter.face(card, rect)
                    self.hits.append(Hit(Pile("tableau", column), rect, len(cards)-row))

        if self.drag:
            start = self.drag.source.bounds
            dx = self.drag.x - self.drag.start_x
            dy = self.drag.y - self.drag.start_y
            for index, card in enumerate(self.drag.cards):
                rect = Rect(start.x+dx, start.y+dy+index*layout.face_step,
                            layout.card_width, layout.card_height)
                self.painter.face(card, rect, tag="drag")

    def _render_spider(self, layout):
        stock = layout.stock()
        self._label(stock, f"DEALS · {self.game.stock_count // 10}")
        if self.game.stock_count:
            self.painter.back(stock)
        else:
            self.painter.slot(stock, "–")
        completed = self.game.completed_runs
        for i in range(8):
            rect = layout.slot(i+2, layout.top)
            self._label(rect, f"RUN {i+1}")
            if i < len(completed):
                self.painter.face(Card("K", completed[i]), rect)
            else:
                self.painter.slot(rect, "K")

    def _render_slots(self, layout):
        game = self.session
        heading = f"{self.mode.get()}    ·    Deal #{game.seed}"
        if game.layout == "pyramid":
            heading += f"    ·    Pass {3 - game.recycles_left} of 3"
        self.canvas.create_text(layout.width/2, 19, text=heading, fill=CREAM, font=(FONT, 10))
        for i, slot in enumerate(game.slots):
            if slot["empty"]:
                continue
            rect = layout.slot(slot)
            if slot["card"]:
                self.painter.face(Card.from_code(slot["card"]), rect)
            else:
                self.painter.back(rect)
            if slot["exposed"]:
                self.hits.append(Hit(Pile("slot", i), rect))
        self._render_stock(layout, None)
        if self.selection:
            rect = next(h.bounds for h in self.hits if h.pile == self.selection)
            self.painter.rounded(rect, 7, fill="", outline="#ffcc53", width=5, tag="selection")

    def _pick(self, pile):
        game = self.session
        if game.layout == "tripeaks":
            payload = {"kind": "play", "index": pile.index}
        else:
            code = game.waste[-1].code if pile.kind == "waste" else game.slots[pile.index]["card"]
            if self.selection == pile:
                self._cancel_drag()
                return
            if code.startswith("K"):
                payload = {"kind": "remove", "first": vars(pile)}
            elif self.selection is None:
                self.selection = pile
                self.status.set(f"{code} selected. Choose its partner or press Escape.")
                self.render()
                return
            else:
                payload = {"kind": "remove", "first": vars(self.selection), "second": vars(pile)}
        self.selection = None
        try:
            game.action(payload)
            self.status.set(self._prompt())
        except (IllegalMoveError, RuntimeError) as error:
            self.status.set(str(error))
        self.render()
        self._check_finish()

    def _render_stock(self, layout, dragged):
        game = self.game
        stock = layout.stock()
        self._label(stock, f"STOCK · {game.stock_count}")
        if game.stock_count:
            self.painter.back(stock)
        else:
            self.painter.slot(stock, "↻" if not self.session or game.can_draw else "–")
        waste = layout.waste()
        self._label(waste, "WASTE")
        self.painter.slot(waste)
        waste_cards = game.waste
        if dragged and dragged.pile.kind == "waste":
            waste_cards = waste_cards[:-1]
        visible_waste = waste_cards[-(game.draw_count or 1):]
        for index, card in enumerate(visible_waste):
            rect = Rect(waste.x + index * layout.card_width * .35,
                        waste.y, waste.width, waste.height)
            self.painter.face(card, rect)
            if index == len(visible_waste) - 1 and (not self.session or game.layout != "tripeaks"):
                self.hits.append(Hit(Pile("waste"), rect))

    def _update_controls(self):
        enabled = "disabled" if self.finishing else "normal"
        self.deal_button.configure(state=enabled)
        self.exit_button.configure(state=enabled)
        self.selector.configure(state=enabled)
        self.undo_button.configure(state=enabled if self.game.moves and not self.game.won
                                   else "disabled")

    def _show_blocked_yukon(self):
        if not self._blocked_notice:
            return
        choices = [("new", "New Game"), (None, "View Board")]
        if self.game.moves:
            choices.insert(0, ("undo", "Undo"))
        action = choose_action(self.root, "No legal moves left in Yukon",
                               "Undo the last move to try a different path." if self.game.moves
                               else "This deal has no opening move. Try a new game.", choices)
        if action == "undo":
            self.undo()
        elif action == "new":
            self.new_game()

    def _check_finish(self):
        """Check the engine's move availability and validated winning plan."""
        if not self.session:
            return
        if self.session.game_id == "yukon" and self.session.blocked:
            self.status.set(self._prompt())
            if not self._blocked_notice:
                self._blocked_notice = True
                # Let the table appear first, including on checkpoint resume.
                self.root.after_idle(self._show_blocked_yukon)
            return
        self._blocked_notice = False
        if self.game.won:
            self.win_title = random.choice(["Beautifully played!", "Nicely done!",
                                            "A well-earned victory!", "What a finish!"])
            self.status.set("You won! Your statistics have been saved.")
            self.canvas.yview_moveto(0)
            self.render()
            if self.motion.get():
                self._celebrate()
        elif self.session.auto_finish:
            self.finishing = True
            self._update_controls()
            self.canvas.yview_moveto(0)
            self.status.set("Moving the remaining cards to the foundations…")
            self._finish_step()

    def _finish_step(self):
        action = self.session.auto_finish[0]
        if not self.motion.get() or action["kind"] == "draw":
            self.root.after(120 if self.motion.get() else 0, self._commit_step, action)
            return
        source = Pile(**action["source"])
        hit = next((h for h in self.hits if h.pile == source and h.count == 1), None)
        if not hit:
            self.root.after_idle(self._commit_step, action)
            return
        target = self.layout.foundation(action["target"]["index"])
        card, = moving_cards(self.game, hit)
        self.painter.face(card, hit.bounds, tag="flight")
        dx, dy = target.x - hit.bounds.x, target.y - hit.bounds.y

        def advance(frame):
            if frame == 10:
                self._commit_step(action)
                return
            self.canvas.move("flight", dx / 10, dy / 10)
            self.root.after(16, advance, frame + 1)
        advance(0)

    def _commit_step(self, action):
        try:
            self.session.action(action)
            self.finishing = bool(self.session.auto_finish)
        except (IllegalMoveError, RuntimeError) as error:
            self.finishing = False
            self.status.set(str(error))
            self.render()
            return
        self.render()
        if self.finishing:
            self._finish_step()
        else:
            self._check_finish()

    def _show_win(self, width, height):
        victory = self.session.victory if self.session else None
        lines = victory_lines(self.mode.get(), victory)
        x, y = width / 2, self.canvas.canvasy(height * .45)
        self.canvas.create_rectangle(x-260, y-90, x+260, y+90, fill=HEADER, outline=GOLD, width=2)
        self.canvas.create_text(x, y-42, text=self.win_title or "You win!", fill=GOLD,
                                font=(FONT, 22, "bold"))
        self.canvas.create_text(x, y+25, text="\n".join(lines), justify="center",
                                width=495, fill=CREAM, font=(FONT, 11))

    def _celebrate(self):
        colors = ["#ffcf71", "#ff778f", "#9ef1bf", "#79d9ff", "#d6b0ff", "#fff4da"]
        pieces = []
        height = self.canvas.winfo_height()
        for i in range(80):
            x = random.randrange(self.canvas.winfo_width())
            y = random.randrange(-height, 0)
            item = self.canvas.create_rectangle(x, y, x+7, y+12, fill=colors[i % len(colors)],
                                                outline="", tags="confetti")
            pieces.append((item, random.uniform(-2, 2), height * random.uniform(.02, .035)))

        def fall(frame):
            if frame == 100 or not self.motion.get() or not self.canvas.find_withtag("confetti"):
                self.canvas.delete("confetti")
                self._confetti_timer = None
                return
            for item, dx, dy in pieces:
                self.canvas.move(item, dx, dy)
            self._confetti_timer = self.root.after(25, fall, frame + 1)
        fall(0)

    def _draw(self) -> None:
        self.selection = None
        try:
            drawn = self.game.draw()
            if self.session and self.game.layout != "columns":
                self.status.set(self._prompt())
            else:
                self.status.set(f"Drew {len(drawn)} card(s)." if drawn else "Recycled the waste into the stock.")
        except (IllegalMoveError, RuntimeError) as error:
            self.status.set(str(error))
        self.render()
        self._check_finish()

    def _press(self, event: tk.Event) -> None:
        if self.finishing or self.game.won:
            return
        x, y = self._point(event)
        if (not self.session or self.session.stock_action) and self.layout.stock().contains(x, y):
            self._draw()
            return
        source = hit_test(self.hits, x, y)
        if source is None:
            return
        if self.session and self.session.slots:
            self._pick(source.pile)
            return
        self.drag = _Drag(source, moving_cards(self.game, source),
                          x, y, x, y)
        self.canvas.configure(cursor="fleur")
        self.render()

    def _motion(self, event: tk.Event) -> None:
        if self.drag:
            x, y = self._point(event)
            self.canvas.move("drag", x-self.drag.x, y-self.drag.y)
            self.drag.x, self.drag.y = x, y
            if not self._scroll_timer:
                self._scroll_timer = self.root.after(35, self._scroll_drag)

    def _scroll_drag(self):
        """Keep the dragged cards under the pointer when a long column scrolls."""
        self._scroll_timer = None
        if not self.drag:
            return
        top = self.canvas.canvasy(0)
        y = self.drag.y - top
        if 40 <= y <= self.canvas.winfo_height() - 40:
            return
        self.canvas.yview_scroll(-1 if y < 40 else 1, "units")
        offset = self.canvas.canvasy(0) - top
        if offset:
            self.canvas.move("drag", 0, offset)
            self.drag.y += offset
            self._scroll_timer = self.root.after(35, self._scroll_drag)

    def _release(self, event: tk.Event) -> None:
        if self.drag is None:
            return
        drag, self.drag = self.drag, None
        self.canvas.configure(cursor="")
        x, y = self._point(event)
        if abs(x-drag.start_x) + abs(y-drag.start_y) < 5:
            self.render()
            return
        target = hit_test(self.layout.targets(), x, y)
        if target is None:
            # The grabbed point can be inside a gap: try the dragged lead card's center.
            bounds = drag.source.bounds
            cx = bounds.x + bounds.width/2 + x-drag.start_x
            cy = bounds.y + bounds.height/2 + y-drag.start_y
            target = hit_test(self.layout.targets(), cx, cy)
        if target:
            try:
                apply_move(self.game, drag.source, target.pile)
                self.status.set("Moved card" + ("s." if len(drag.cards)>1 else "."))
            except (IllegalMoveError, RuntimeError) as error:
                self.status.set(str(error).capitalize() + ".")
        else:
            self.status.set("Drop onto a valid pile.")
        self.render()
        self._check_finish()

    def _double(self, event: tk.Event) -> None:
        if self.finishing or self.game.won:
            return
        if self.session and not self.game.foundations:
            # A double-click never sends a Spider or layout card to a suit pile.
            if self.game.slots:
                self._press(event)
            return
        self.drag = None
        self.render()
        source = hit_test(self.hits, *self._point(event))
        if source and source.pile.kind in ("tableau", "waste", "cell") and source.count == 1:
            card = moving_cards(self.game, source)[0]
            try:
                apply_move(self.game, source, Pile("foundation", card.suit))
                self.status.set("Moved card to foundation.")
            except (IllegalMoveError, RuntimeError) as error:
                self.status.set(str(error).capitalize() + ".")
            self.render()
            self._check_finish()

    def _hover(self, event: tk.Event) -> None:
        if not self.drag:
            x, y = self._point(event)
            active = (((not self.session or self.session.stock_action) and self.layout.stock().contains(x, y))
                      or hit_test(self.hits, x, y))
            self.canvas.configure(cursor="hand2" if active and not self.game.won and not self.finishing else "")

    def _point(self, event: tk.Event) -> Tuple[float, float]:
        return self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)

    def _wheel(self, event: tk.Event) -> None:
        if event.delta:
            self.canvas.yview_scroll(-2 if event.delta > 0 else 2, "units")

    def _cancel_drag(self) -> None:
        if self.selection:
            self.selection = None
            self.status.set(self._prompt())
        self.drag = None
        self.canvas.configure(cursor="")
        self.render()


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Play SoloDeck solitaire.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--draw", type=int, choices=(1, 3))
    mode.add_argument("--game", metavar="ID", help="klondike-1, klondike-3, freecell, yukon, tripeaks, pyramid, spider-1, spider-2 or spider-4")
    parser.add_argument("--no-animations", action="store_true", help="disable motion effects")
    parser.add_argument("--seed", type=int, help="replay a reproducible deal")
    parser.add_argument("--deck", metavar="FOLDER", help="custom card images, named by card code")
    parser.add_argument("--back", metavar="IMAGE", help="override the card back image")
    parser.add_argument("--card-size", choices=CARD_SIZES, default="standard",
                        help="initial size preference (fits the window)")
    args = parser.parse_args(argv)
    if args.seed is not None and not 0 <= args.seed < 2**64:
        parser.error("--seed must be an unsigned 64-bit integer")
    try:
        artwork = CardArtwork(args.deck, args.back)
    except ArtworkError as error:
        parser.error(str(error))
    try:
        session = SoloDeck()
    except (OSError, RuntimeError) as error:
        parser.error(f"Could not launch SoloDeck: {error}")
    try:
        if args.game is not None and args.game not in session.games:
            parser.error(f"unknown game {args.game!r}. Choose from {', '.join(session.games)}")
        root = tk.Tk()
        root.withdraw()
        requested = args.game or (f"klondike-{args.draw}" if args.draw else None)
        try:
            if not start_session(root, session, requested, args.seed):
                root.destroy()
                return
        except (IllegalMoveError, RuntimeError) as error:
            messagebox.showerror("Could not start SoloDeck", str(error), parent=root)
            root.destroy()
            return
        SolitaireWindow(root, session, artwork=artwork, card_size=args.card_size,
                        animations=not args.no_animations and animations_enabled())
        root.deiconify()
        root.mainloop()
    finally:
        session.shutdown()


if __name__ == "__main__":
    main()
