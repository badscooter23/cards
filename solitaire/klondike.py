"""Game rules for Klondike solitaire, built on Card, Deck, and Board."""

from dataclasses import dataclass
from random import Random
from typing import Iterable, List, Optional, Tuple

from cards import Board, Card, Deck


class IllegalMoveError(ValueError):
    """The requested action is not legal in this game state."""


@dataclass(frozen=True)
class _Snapshot:
    stock: Tuple[Card, ...]
    waste: Tuple[Card, ...]
    tableau: Tuple[Tuple[Card, ...], ...]
    face_down: Tuple[int, ...]
    foundations: Tuple[Tuple[Card, ...], ...]


class Klondike:
    """Seven-column Klondike with unlimited stock passes and optional undo.

    Column indices are zero-based. The four foundations are in the library's
    suit order (spades, hearts, diamonds, clubs). An optional ordered deck
    must contain exactly the 52 distinct standard cards; otherwise a new
    shuffled deck is used. A seed makes the shuffle reproducible.
    """

    def __init__(
        self,
        *,
        draw_count: int = 1,
        seed: Optional[int] = None,
        deck: Optional[Iterable[Card]] = None,
    ) -> None:
        if type(draw_count) is not int or draw_count not in (1, 3):
            raise ValueError("draw_count must be 1 or 3")
        if deck is not None and seed is not None:
            raise ValueError("specify either an ordered deck or a seed")
        self._draw_count = draw_count
        self._stock = Deck(deck)
        if len(self._stock) != 52 or len({card.code for card in self._stock}) != 52:
            raise ValueError("Klondike requires 52 distinct standard cards")
        if deck is None:
            self._stock.shuffle(Random(seed))
        self._board = Board(7)
        # Deal in staggered rows: each round starts one column further right.
        for row in range(7):
            for column in range(row, 7):
                self._board.deal_to(self._stock, column)
        self._face_down = list(range(7))
        self._waste: List[Card] = []
        self._foundations: List[List[Card]] = [[] for _ in range(4)]
        self._history: List[_Snapshot] = []

    @property
    def draw_count(self) -> int:
        return self._draw_count

    @property
    def stock_count(self) -> int:
        return len(self._stock)

    @property
    def waste(self) -> Tuple[Card, ...]:
        """Waste cards from bottom to top; only the last is playable."""
        return tuple(self._waste)

    @property
    def tableau(self) -> Tuple[Tuple[Card, ...], ...]:
        """Full tableau snapshot, including hidden cards (for analysis)."""
        return self._board.columns

    @property
    def face_down(self) -> Tuple[int, ...]:
        return tuple(self._face_down)

    @property
    def foundations(self) -> Tuple[Tuple[Card, ...], ...]:
        return tuple(tuple(pile) for pile in self._foundations)

    @property
    def won(self) -> bool:
        return all(len(pile) == 13 for pile in self._foundations)

    @property
    def moves(self) -> int:
        """Number of actions since the original deal, excluding undone ones."""
        return len(self._history)

    def visible_column(self, column: int) -> Tuple[Card, ...]:
        self._check_column(column)
        return self.tableau[column][self._face_down[column]:]

    @staticmethod
    def _check_column(column: int) -> None:
        if type(column) is not int or not 0 <= column < 7:
            raise IllegalMoveError("tableau column must be between 0 and 6")

    @staticmethod
    def _red(card: Card) -> bool:
        return card.suit in (2, 3)

    @staticmethod
    def _rank(card: Card) -> int:
        # The general-purpose Card uses ace-high rank 14; Klondike is ace-low.
        return 1 if card.rank == 14 else card.rank

    @classmethod
    def _stacks_on(cls, card: Card, base: Card) -> bool:
        return cls._rank(card) == cls._rank(base) - 1 and cls._red(card) != cls._red(base)

    def _check_destination(self, card: Card, destination: int) -> None:
        self._check_column(destination)
        visible = self.visible_column(destination)
        if visible:
            if not self._stacks_on(card, visible[-1]):
                raise IllegalMoveError("tableau builds down by rank in alternating colors")
        elif card.rank != 13:
            raise IllegalMoveError("only a king can fill an empty tableau column")

    def _check_foundation(self, card: Card) -> None:
        pile = self._foundations[card.suit - 1]
        if self._rank(card) != len(pile) + 1:
            raise IllegalMoveError("foundations build up from ace to king in the same suit")

    def _waste_top(self) -> Card:
        if not self._waste:
            raise IllegalMoveError("the waste is empty")
        return self._waste[-1]

    def _tableau_top(self, column: int) -> Card:
        visible = self.visible_column(column)
        if not visible:
            raise IllegalMoveError("the tableau column is empty")
        return visible[-1]

    def _remember(self) -> None:
        self._history.append(
            _Snapshot(self._stock.cards, self.waste, self.tableau,
                      self.face_down, self.foundations)
        )

    def undo(self) -> None:
        """Restore the exact previous state, including hidden-card counts."""
        if not self._history:
            raise IllegalMoveError("there is nothing to undo")
        previous = self._history.pop()
        self._stock = Deck(previous.stock)
        self._waste = list(previous.waste)
        self._board = Board(7)
        for column, cards in enumerate(previous.tableau):
            for card in cards:
                self._board.place(card, column)
        self._face_down = list(previous.face_down)
        self._foundations = [list(pile) for pile in previous.foundations]

    def draw(self) -> Tuple[Card, ...]:
        """Draw up to draw_count cards. If stock is empty, recycle the waste.

        Recycling is an action of its own and returns an empty tuple.
        Waste order is preserved so the earliest remaining card is drawn first.
        """
        if not self._stock and not self._waste:
            raise IllegalMoveError("both stock and waste are empty")
        self._remember()
        if not self._stock:
            self._stock = Deck(self._waste)
            self._waste.clear()
            return ()
        drawn = self._stock.deal(min(self.draw_count, len(self._stock)))
        self._waste.extend(drawn)
        return tuple(drawn)

    def _reveal(self, column: int) -> None:
        # A newly exposed face-down card flips automatically.
        if self._face_down[column] and not self.visible_column(column):
            self._face_down[column] -= 1

    def move_tableau(self, source: int, destination: int, count: int = 1) -> None:
        """Move a face-up, descending alternating-color run of count cards."""
        self._check_column(source)
        self._check_column(destination)
        if source == destination:
            raise IllegalMoveError("choose two different tableau columns")
        visible = self.visible_column(source)
        if type(count) is not int or not 1 <= count <= len(visible):
            raise IllegalMoveError("select a positive number of face-up cards")
        run = visible[-count:]
        if not all(self._stacks_on(card, base) for base, card in zip(run, run[1:])):
            raise IllegalMoveError("the selected cards are not a valid run")
        self._check_destination(run[0], destination)
        self._remember()
        for _ in run:
            self._board.pop(source)
        for card in run:
            self._board.place(card, destination)
        self._reveal(source)

    def waste_to_tableau(self, destination: int) -> None:
        card = self._waste_top()
        self._check_destination(card, destination)
        self._remember()
        self._board.place(self._waste.pop(), destination)

    def tableau_to_foundation(self, column: int) -> None:
        card = self._tableau_top(column)
        self._check_foundation(card)
        self._remember()
        self._foundations[card.suit - 1].append(self._board.pop(column))
        self._reveal(column)

    def waste_to_foundation(self) -> None:
        card = self._waste_top()
        self._check_foundation(card)
        self._remember()
        self._foundations[card.suit - 1].append(self._waste.pop())

    def foundation_to_tableau(self, suit: int, destination: int) -> None:
        """Return the top foundation card to the tableau, if legal."""
        if type(suit) is not int or not 1 <= suit <= 4:
            raise IllegalMoveError("foundation suit must be between 1 and 4")
        pile = self._foundations[suit - 1]
        if not pile:
            raise IllegalMoveError("the foundation is empty")
        self._check_destination(pile[-1], destination)
        self._remember()
        self._board.place(pile.pop(), destination)
