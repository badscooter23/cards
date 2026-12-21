"""Deck construction, shuffling, and dealing."""

import random
from collections import Counter
from typing import Iterable, Iterator, List, Optional, Tuple

from .card import Card


class InsufficientCardsError(ValueError):
    """A draw or deal needs more cards than the deck contains."""


def _validate_count(count: int, name: str = "count") -> None:
    if not isinstance(count, int) or isinstance(count, bool):
        raise TypeError(f"{name} must be an integer")
    if count < 0:
        raise ValueError(f"{name} must be nonnegative")


class Deck:
    """An ordered collection of cards.

    With no argument, creates the 52 standard cards in suit-major order
    (spades, hearts, diamonds, clubs; ranks 2 through ace).
    An explicit iterable creates a custom deck, including empty or multi-deck
    collections. The first card is always the top of the deck.
    """

    def __init__(self, cards: Optional[Iterable[Card]] = None) -> None:
        self._cards = (
            [Card(rank, suit) for suit in range(1, 5) for rank in range(2, 15)]
            if cards is None
            else list(cards)
        )
        if not all(isinstance(card, Card) for card in self._cards):
            raise TypeError("a deck can contain only Card instances")

    @classmethod
    def from_suits(cls, suits: Iterable, copies: int = 1) -> "Deck":
        """Repeat an ordered sequence of full suits, from two through ace."""
        _validate_count(copies, "copies")
        pack = [Card(rank, suit) for suit in suits for rank in range(2, 15)]
        return cls(pack * copies)

    def same_cards(self, other: "Deck") -> bool:
        """Compare the number of copies of every card, ignoring order."""
        return Counter(self._cards) == Counter(other.cards)

    @property
    def cards(self) -> Tuple[Card, ...]:
        """Return an immutable snapshot in draw order."""
        return tuple(self._cards)

    def __len__(self) -> int:
        return len(self._cards)

    def __iter__(self) -> Iterator[Card]:
        return iter(self.cards)

    def __repr__(self) -> str:
        return f"Deck({self._cards!r})"

    def shuffle(self, rng: Optional[random.Random] = None) -> None:
        """Shuffle in place; optionally supply a seeded random generator."""
        if rng is None:
            random.shuffle(self._cards)
        else:
            rng.shuffle(self._cards)

    def peek(self) -> Card:
        """Return the top card without removing it."""
        if not self._cards:
            raise InsufficientCardsError("deck is empty")
        return self._cards[0]

    def draw(self) -> Card:
        """Remove and return the top card."""
        return self.deal(1)[0]

    def deal(self, count: int) -> List[Card]:
        """Remove and return count cards in draw order.

        If there are too few cards, raise InsufficientCardsError without
        changing the deck.
        """
        _validate_count(count)
        if count > len(self):
            raise InsufficientCardsError(
                f"cannot deal {count} cards from a deck of {len(self)}"
            )
        result = self._cards[:count]
        del self._cards[:count]
        return result
