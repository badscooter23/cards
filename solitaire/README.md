# Solitaire

An independent Klondike game engine and graphical desktop application.
It uses the sibling [cards library](../README.md) for cards, decks, and
tableaus; that library has no knowledge of any particular game.

## Play

From the repository root:

```sh
python -m solitaire
python -m solitaire --draw 3 --seed 42
```

Python 3.8+, Tkinter, and Pillow are required for the graphical interface.
Tkinter comes with most Python desktop installations; on Linux it may be
provided by the system's Python Tk package. Pillow is installed with
Solitaire and provides antialiased scaling of the locally bundled artwork.
The complete classic deck has large rank and suit indices, traditional
illustrated court cards, and a navy Goodall-style back. Both rank and suit
remain exposed when cards overlap. See the [artwork credits](assets/cards/CREDITS.md).

The two projects can be installed independently. Install the local
cards library first, then Solitaire:

```sh
python -m pip install -e .
python -m pip install -e ./solitaire
solitaire
```

## Controls

- Click the stock to draw one or three cards. Click its empty slot to
  recycle the waste.
- Drag the top waste card, a face-up tableau card (and all cards below it),
  or the top foundation card to another legal pile.
- Drag an exposed card to its matching suit foundation, or double-click it
  to send it there automatically if legal.
- Click **Undo** or press Ctrl+Z to reverse the last action.
- Choose Draw 1 or Draw 3 for the next deal, then click **New game**.
- Scroll the table if a long column extends beyond the window.

The tableau builds down in alternating colors, with aces low. Only kings
can fill empty columns. Hidden cards flip automatically when exposed.
The four foundations build up by suit from ace to king. Winning requires
all 52 cards on the foundations. Both draw modes allow unlimited stock
passes and legal moves back from a foundation.

## Engine API

The rules can be reused independently of the graphical application:

```python
from solitaire import Klondike, IllegalMoveError

game = Klondike(seed=42, draw_count=1)
print(game.stock_count)        # 24
print(game.visible_column(0))  # first column's exposed card
game.draw()
try:
    game.waste_to_foundation()
except IllegalMoveError as error:
    print(error)
```

Column indices are zero-based. Foundation suit indices follow the
cards library (1–4, spades, hearts, diamonds, clubs).

| Operation | Description |
| --- | --- |
| `Klondike(seed=None, draw_count=1, deck=None)` | Create a game; optionally pass an ordered 52-card deck instead of a seed. |
| `draw()` | Draw a batch, or recycle the waste as its own action. |
| `move_tableau(source, destination, count=1)` | Move a run of exposed cards. |
| `waste_to_tableau(destination)` | Move the waste's top card. |
| `tableau_to_foundation(column)` | Move the tableau's exposed card to its suit foundation. |
| `waste_to_foundation()` | Move the waste's top card to its suit foundation. |
| `foundation_to_tableau(suit, destination)` | Return a top foundation card to the tableau. |
| `undo()` | Restore the exact previous game state. |
| `tableau`, `face_down`, `waste`, `foundations` | Immutable state snapshots. |
| `visible_column(column)` | The public, face-up part of a tableau column. |
| `stock_count`, `moves`, `won` | Game statistics. |

An illegal action raises `IllegalMoveError` without changing the game.
The full tableau includes hidden identities for simulation and testing;
the GUI only renders their card backs.
