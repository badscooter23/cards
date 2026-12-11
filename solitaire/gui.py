"""A mouse-driven Klondike table with high-resolution card artwork."""

import argparse
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from typing import List, Optional, Sequence, Tuple

from cards import Card
from PIL import Image, ImageTk

from .klondike import IllegalMoveError, Klondike
from .layout import Hit, Pile, Rect, TableLayout, hit_test


FELT = "#124c42"
HEADER = "#102f2b"
GOLD = "#e4c58b"
CREAM = "#f8f4e9"
SUITS = {1: "♠", 2: "♥", 3: "♦", 4: "♣"}
FONT = "DejaVu Sans"


def moving_cards(game: Klondike, source: Hit) -> Tuple[Card, ...]:
    pile = source.pile
    if pile.kind == "tableau":
        visible = game.visible_column(pile.index)
        if not 1 <= source.count <= len(visible):
            raise IllegalMoveError("select only face-up cards")
        return visible[-source.count:]
    if pile.kind == "waste" and game.waste:
        return (game.waste[-1],)
    if pile.kind == "foundation" and game.foundations[pile.index - 1]:
        return (game.foundations[pile.index - 1][-1],)
    raise IllegalMoveError("there is no card to move")


def apply_move(game: Klondike, source: Hit, target: Pile) -> None:
    """Translate a GUI drop into a validated engine action."""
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
    """Scale bundled card artwork with antialiasing and cache Tk images."""

    def __init__(self, canvas: tk.Canvas) -> None:
        self.canvas = canvas
        self._size: Optional[Tuple[int, int]] = None
        self._images = {}
        self._art_dir = Path(__file__).resolve().parent / "assets" / "cards"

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
            with Image.open(self._art_dir / f"{name}.png") as original:
                scaled = original.convert("RGBA").resize(size, Image.Resampling.LANCZOS)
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
    """Interactive Klondike GUI. Game mutations always go through the engine."""

    def __init__(self, root: tk.Tk, game: Klondike) -> None:
        self.root = root
        self.game = game
        self.drag: Optional[_Drag] = None
        self.hits: List[Hit] = []
        self.layout = TableLayout(1080, 650, tuple(map(len, game.tableau)), game.face_down)
        root.title("Solitaire · Klondike")
        root.geometry("1120x800")
        root.minsize(800, 620)
        root.configure(bg=HEADER)

        toolbar = tk.Frame(root, bg=HEADER, padx=20, pady=14)
        toolbar.pack(fill="x")
        title = tk.Frame(toolbar, bg=HEADER)
        title.pack(side="left")
        tk.Label(title, text="♠  KLONDIKE", bg=HEADER, fg=GOLD,
                 font=(FONT, 19, "bold")).pack(anchor="w")
        tk.Label(title, text="CLASSIC SOLITAIRE", bg=HEADER, fg="#b4cabc",
                 font=(FONT, 9)).pack(anchor="w")
        self.mode = tk.IntVar(value=game.draw_count)
        controls = tk.Frame(toolbar, bg=HEADER)
        controls.pack(side="right")
        self._button(controls, "New game", self.new_game).pack(side="right", padx=(10, 0))
        self.undo_button = self._button(controls, "Undo", self.undo)
        self.undo_button.pack(side="right", padx=7)
        for count in (3, 1):
            tk.Radiobutton(controls, text=f"Draw {count}", value=count, variable=self.mode,
                           bg=HEADER, fg=CREAM, selectcolor="#236656",
                           activebackground=HEADER, activeforeground=GOLD,
                           font=(FONT, 10), indicatoron=False, bd=0, padx=11,
                           pady=8).pack(side="right", padx=2)
        tk.Label(controls, text="Next deal:", bg=HEADER, fg="#b4cabc",
                 font=(FONT, 9)).pack(side="right", padx=5)
        table = tk.Frame(root, bg=FELT)
        table.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(table, bg=FELT, bd=0, highlightthickness=0,
                                yscrollincrement=24)
        scrollbar = tk.Scrollbar(table, orient="vertical", command=self.canvas.yview)
        scrollbar.pack(side="right", fill="y")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.painter = CardPainter(self.canvas)
        footer = tk.Frame(root, bg=HEADER, padx=20, pady=10)
        footer.pack(fill="x")
        self.status = tk.StringVar(value="Drag cards between columns, or onto their foundations.")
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
        root.bind("<Escape>", lambda event: self._cancel_drag())
        self.render()

    @staticmethod
    def _button(parent: tk.Widget, text: str, command) -> tk.Button:
        return tk.Button(parent, text=text, command=command, bg="#e1c48c", fg=HEADER,
                         activebackground="#f6dfa9", activeforeground=HEADER,
                         relief="flat", bd=0, padx=14, pady=8, font=(FONT, 10, "bold"),
                         cursor="hand2")

    def new_game(self) -> None:
        self.drag = None
        self.game = Klondike(draw_count=self.mode.get())
        self.status.set("New deal. Click the stock to draw cards.")
        self.canvas.yview_moveto(0)
        self.render()

    def undo(self) -> None:
        self.drag = None
        try:
            self.game.undo()
            self.status.set("Undid the last move.")
        except IllegalMoveError as error:
            self.status.set(str(error))
        self.render()

    def _resize(self, event: tk.Event) -> None:
        self.drag = None
        self.render()

    def _label(self, rect: Rect, label: str) -> None:
        self.canvas.create_text(rect.x + rect.width/2, rect.y - 15, text=label,
                                fill="#c1d8cb", font=(FONT, 9, "bold"))

    def render(self) -> None:
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if width <= 1 or height <= 1:
            width, height = 1080, 650
        game = self.game
        self.layout = layout = TableLayout(width, height, tuple(map(len, game.tableau)), game.face_down)
        self.canvas.delete("all")
        self.canvas.configure(scrollregion=(0, 0, width, layout.height))
        self.hits = []
        dragged = self.drag.source if self.drag else None

        stock = layout.stock()
        self._label(stock, f"STOCK · {game.stock_count}")
        if game.stock_count:
            self.painter.back(stock)
        else:
            self.painter.slot(stock, "↻")
        waste = layout.waste()
        self._label(waste, "WASTE")
        self.painter.slot(waste)
        waste_cards = game.waste
        if dragged and dragged.pile.kind == "waste":
            waste_cards = waste_cards[:-1]
        visible_waste = waste_cards[-game.draw_count:]
        for index, card in enumerate(visible_waste):
            rect = Rect(waste.x + index * layout.card_width * .35,
                        waste.y, waste.width, waste.height)
            self.painter.face(card, rect)
            if index == len(visible_waste) - 1:
                self.hits.append(Hit(Pile("waste"), rect))

        for suit, foundation in enumerate(game.foundations, 1):
            rect = layout.foundation(suit)
            self._label(rect, f"{SUITS[suit]}  " + ("SPADES", "HEARTS", "DIAMONDS", "CLUBS")[suit-1])
            self.painter.slot(rect, SUITS[suit])
            if dragged and dragged.pile == Pile("foundation", suit):
                foundation = foundation[:-1]
            if foundation:
                self.painter.face(foundation[-1], rect)
                self.hits.append(Hit(Pile("foundation", suit), rect))

        self.canvas.create_line(layout.left, layout.tableau_y - 26,
                                width-layout.left, layout.tableau_y-26, fill="#387263")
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

        complete = sum(map(len, game.foundations))
        self.stats.set(f"Draw {game.draw_count}  ·  {complete}/52  ·  {game.moves} moves")
        self.undo_button.configure(state="normal" if game.moves else "disabled")
        if game.won:
            self.status.set("You won! All four foundations are complete.")
            self.canvas.create_rectangle(width/2-170, height/2-47, width/2+170,
                                         height/2+47, fill=HEADER, outline=GOLD, width=2)
            self.canvas.create_text(width/2, height/2-9, text="YOU WIN!", fill=GOLD,
                                    font=(FONT, 24, "bold"))
            self.canvas.create_text(width/2, height/2+23, text="Start a new game to play again.",
                                    fill=CREAM, font=(FONT, 10))

    def _draw(self) -> None:
        try:
            drawn = self.game.draw()
            self.status.set(f"Drew {len(drawn)} card(s)." if drawn else "Recycled the waste into the stock.")
        except IllegalMoveError as error:
            self.status.set(str(error))
        self.render()

    def _press(self, event: tk.Event) -> None:
        if self.game.won:
            return
        x, y = self._point(event)
        if self.layout.stock().contains(x, y):
            self._draw()
            return
        source = hit_test(self.hits, x, y)
        if source is None:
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
            except IllegalMoveError as error:
                self.status.set(str(error).capitalize() + ".")
        else:
            self.status.set("Drop onto a tableau column or foundation.")
        self.render()

    def _double(self, event: tk.Event) -> None:
        if self.game.won:
            return
        self.drag = None
        self.render()
        source = hit_test(self.hits, *self._point(event))
        if source and source.pile.kind in ("tableau", "waste") and source.count == 1:
            card = moving_cards(self.game, source)[0]
            try:
                apply_move(self.game, source, Pile("foundation", card.suit))
                self.status.set("Moved card to foundation.")
            except IllegalMoveError as error:
                self.status.set(str(error).capitalize() + ".")
            self.render()

    def _hover(self, event: tk.Event) -> None:
        if not self.drag:
            x, y = self._point(event)
            active = self.layout.stock().contains(x, y) or hit_test(self.hits, x, y)
            self.canvas.configure(cursor="hand2" if active and not self.game.won else "")

    def _point(self, event: tk.Event) -> Tuple[float, float]:
        return self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)

    def _wheel(self, event: tk.Event) -> None:
        if event.delta:
            self.canvas.yview_scroll(-2 if event.delta > 0 else 2, "units")

    def _cancel_drag(self) -> None:
        self.drag = None
        self.canvas.configure(cursor="")
        self.render()


def main(argv: Optional[Sequence[str]] = None) -> None:
    parser = argparse.ArgumentParser(description="Play graphical Klondike solitaire.")
    parser.add_argument("--draw", type=int, choices=(1, 3), default=1)
    parser.add_argument("--seed", type=int, help="replay a reproducible deal")
    args = parser.parse_args(argv)
    root = tk.Tk()
    SolitaireWindow(root, Klondike(draw_count=args.draw, seed=args.seed))
    root.mainloop()


if __name__ == "__main__":
    main()
