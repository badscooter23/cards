# cards

A lightweight, dependency-free Python library for standard playing cards,
decks, and column-based tableaus. It started as a 2019 Jupyter notebook
experiment and is now a reusable, game-agnostic toolkit.

## SoloDeck and portable card core

[**SoloDeck**](solodeck/README.md) has nine ways to play across six games.
The native Tk window and web app use the same Rust engine, including
undo, seeded deals, game rules and per-mode statistics. See the
[development roadmap](solodeck/ROADMAP.md) for the rules and tests.

The [cards-core](cards-core/README.md) crate provides portable card,
deck, column and overlapping board operations. The original Python
Klondike API remains available.

## Install

Requires Python 3.8 or later. From this repository:

```sh
python -m pip install -e .
```

There are no third-party runtime dependencies. For a regular (non-editable)
installation, use `python -m pip install .`.

## Quick start

```python
from random import Random
from cards import Card, Deck, Board

ace = Card("A", "s")
assert ace == Card(14, 1) == Card.from_code("As")
print(ace)  # (As)

deck = Deck()
deck.shuffle(Random(42))  # reproducible shuffle
hand = deck.deal(5)
print(hand)
print(len(deck))  # 47

deck = Deck()
deck.shuffle(Random(42))
board = Board(columns=4)
board.deal_rows(deck, 13)
print(board)
assert board.column_depths == (13, 13, 13, 13)
assert len(deck) == 0
```

## API

### Card

| Operation | Description |
| --- | --- |
| `Card(rank, suit)` | Rank 2–14 or 2–9/T/J/Q/K/A; suit 1–4 or s/h/d/c. Strings are case-insensitive. |
| `Card.from_code("As")` | Parse a compact two-character code (ten is T). |
| `Card.from_repr("(As)")` | Parse the parenthesized representation. |
| `card.rank`, `card.suit`, `card.code` | Numeric rank/suit and the compact code. |

Suit numbers 1, 2, 3, 4 correspond to spades, hearts, diamonds, and clubs.
Cards are immutable, comparable for equality, and hashable, so they can be
used in sets and as dictionary keys. Invalid card values raise
`InvalidCardError` (a subclass of `ValueError`); incorrect input types
raise `TypeError`.

### Deck

| Operation | Description |
| --- | --- |
| `Deck()` | Create an ordered standard 52-card deck, without jokers. |
| `Deck(iterable)` | Create a custom deck, permitting repeats and empty decks. |
| `Deck.from_suits("sh", copies=4)` | Four packs of spades and hearts, 104 cards total. |
| `deck.same_cards(other)` | Compare the frequency of each card, ignoring order. |
| `deck.shuffle(rng=None)` | Shuffle in place, optionally using a seeded `random.Random` instance. |
| `deck.peek()` | Return the top card without removing it. |
| `deck.draw()` | Remove and return the top card. |
| `deck.deal(count)` | Remove and return a list of cards in draw order. |
| `len(deck)`, `iter(deck)`, `deck.cards` | Count, iterate, or take an immutable snapshot of the remaining cards. |

The first card is the top of the deck. A fresh standard deck is ordered
by suit (spades, hearts, diamonds, clubs), then rank (two through ace).
If a draw or deal requests too many cards, it raises
`InsufficientCardsError` (a subclass of `ValueError`) without removing
any cards.

### Board

| Operation | Description |
| --- | --- |
| `Board(columns=4)` | Create a tableau with empty columns. |
| `board.place(card, column)` | Place a card at the exposed end of a column. |
| `board.peek(column)`, `board.pop(column)` | Inspect or remove the exposed card. |
| `board.move(source, destination)` | Move the exposed card between columns. |
| `board.deal_to(deck, column)` | Draw one card into a column. |
| `board.deal_row(deck)`, `board.deal_rows(deck, count)` | Deal complete rows from left to right. |
| `board.columns`, `board.column_depths`, `board.max_depth` | Inspect the tableau using immutable snapshots and depth metrics. |
| `board.column_count`, `len(board)`, `str(board)` | Column count, total cards, and printable tableau. |

The board uses zero-based column indices; its printed headers are
one-based for readability. The last card in a column is the exposed card.
Invalid column access or removing a card from an empty column raises
`IndexError`. A deal that cannot be completed leaves both the board and
deck unchanged.

These three classes are game-agnostic building blocks. Game-specific move
legality, scoring, and win conditions belong in a separate layer, such as
the Klondike engine below.

## Companion project: Solitaire

The [desktop game](solitaire/README.md) offers Klondike, FreeCell, Yukon,
TriPeaks, Pyramid and Spider. It runs in
its own Tk window. From this checkout with Python, Tkinter, Pillow and
Rust/Cargo installed, use either command below.

```sh
python -m solitaire
python -m solitaire --game freecell
python -m solitaire --game spider-2
```

See the [Solitaire README](solitaire/README.md) for installation, gameplay,
and its independent game API.

## Development

Run the standard-library unit tests from the repository root (including the separate Solitaire project):

```sh
python -m unittest discover -v
```

The original experiment is now a runnable example in
[`examples/cards.ipynb`](examples/cards.ipynb), showing card creation,
shuffling, dealing, and moving a card on a tableau. To use the notebook,
install the library in the Python environment used by your Jupyter kernel.

The original 2019 notebook remains available in Git history.
