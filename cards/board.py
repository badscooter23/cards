"""A general-purpose tableau made of ordered columns of cards."""

from typing import List, Tuple

from .card import Card
from .deck import Deck, _validate_count


class Board:
    """A card tableau with zero-based columns and no game-specific rules.

    Cards are added to the end of a column. Its last card is the exposed card.
    By default the board has four columns, as in the original notebook.
    """

    def __init__(self, columns: int = 4) -> None:
        _validate_count(columns, "columns")
        if columns == 0:
            raise ValueError("a board must have at least one column")
        self._columns: List[List[Card]] = [[] for _ in range(columns)]

    @property
    def column_count(self) -> int:
        return len(self._columns)

    @property
    def columns(self) -> Tuple[Tuple[Card, ...], ...]:
        """Return an immutable snapshot of the tableau."""
        return tuple(tuple(column) for column in self._columns)

    @property
    def column_depths(self) -> Tuple[int, ...]:
        return tuple(len(column) for column in self._columns)

    @property
    def max_depth(self) -> int:
        return max(self.column_depths)

    def __len__(self) -> int:
        """Return the total number of cards on the board."""
        return sum(self.column_depths)

    def _column(self, index: int) -> List[Card]:
        if not isinstance(index, int) or isinstance(index, bool):
            raise TypeError("column index must be an integer")
        if not 0 <= index < self.column_count:
            raise IndexError(f"column index out of range: {index}")
        return self._columns[index]

    def place(self, card: Card, column: int) -> None:
        """Add a card to the exposed end of a column."""
        target = self._column(column)
        if not isinstance(card, Card):
            raise TypeError("a board can contain only Card instances")
        target.append(card)

    def peek(self, column: int) -> Card:
        """Return the exposed card; raise IndexError for an empty column."""
        return self._column(column)[-1]

    def pop(self, column: int) -> Card:
        """Remove the exposed card; raise IndexError for an empty column."""
        return self._column(column).pop()

    def move(self, source: int, destination: int) -> None:
        """Move the exposed card between columns without enforcing game rules."""
        origin = self._column(source)
        target = self._column(destination)
        target.append(origin.pop())

    def deal_to(self, deck: Deck, column: int) -> Card:
        """Draw a card and add it to the specified column."""
        target = self._column(column)
        card = deck.draw()
        target.append(card)
        return card

    def deal_row(self, deck: Deck) -> None:
        """Deal one card to each column, from left to right."""
        self.deal_rows(deck, 1)

    def deal_rows(self, deck: Deck, count: int) -> None:
        """Deal count rows; leave both objects unchanged if the deck is short."""
        _validate_count(count)
        cards = deck.deal(count * self.column_count)
        for index, card in enumerate(cards):
            self._columns[index % self.column_count].append(card)

    def __str__(self) -> str:
        """Render a tableau, including empty or uneven columns."""
        width = max(4, len(str(self.column_count)))
        row_width = max(1, len(str(self.max_depth)))
        header = " " * row_width + "  " + "  ".join(
            f"{index:^{width}}" for index in range(1, self.column_count + 1)
        )
        rows = [header]
        for row in range(self.max_depth):
            cells = [
                f"{str(column[row]) if row < len(column) else '':^{width}}"
                for column in self._columns
            ]
            rows.append(f"{row + 1:>{row_width}}  " + "  ".join(cells))
        return "\n".join(rows)
