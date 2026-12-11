"""Immutable playing cards and their compact textual representation."""

from dataclasses import dataclass
import re
from types import MappingProxyType
from typing import ClassVar, Mapping, Union


class InvalidCardError(ValueError):
    """A rank, suit, or card code is invalid."""


@dataclass(frozen=True, init=False, repr=False)
class Card:
    """A standard playing card.

    Ranks are 2–14 (ace high), or the symbols 2–9, T, J, Q, K, A.
    Suits are 1–4, or s, h, d, c (spades, hearts, diamonds, clubs).
    String inputs are case-insensitive. Cards are immutable and hashable.
    """

    rank: int
    suit: int

    SUIT_TO_STRING: ClassVar[Mapping[int, str]] = MappingProxyType(
        {1: "s", 2: "h", 3: "d", 4: "c"}
    )
    RANK_TO_STRING: ClassVar[Mapping[int, str]] = MappingProxyType(
        dict(enumerate("23456789TJQKA", start=2))
    )
    STRING_TO_SUIT: ClassVar[Mapping[str, int]] = MappingProxyType(
        {symbol: number for number, symbol in SUIT_TO_STRING.items()}
    )
    STRING_TO_RANK: ClassVar[Mapping[str, int]] = MappingProxyType(
        {symbol: number for number, symbol in RANK_TO_STRING.items()}
    )
    REPR_RE: ClassVar = re.compile(r"\(([2-9TJQKA])([shdc])\)", re.IGNORECASE)
    _CODE_RE: ClassVar = re.compile(r"([2-9TJQKA])([shdc])", re.IGNORECASE)

    def __init__(self, rank: Union[int, str], suit: Union[int, str]) -> None:
        if isinstance(rank, str):
            try:
                rank = self.STRING_TO_RANK[rank.upper()]
            except KeyError:
                raise InvalidCardError(f"{rank!r} is not a valid rank") from None
        elif not isinstance(rank, int) or isinstance(rank, bool):
            raise TypeError("rank must be an integer or string")
        if rank not in self.RANK_TO_STRING:
            raise InvalidCardError(f"{rank!r} is not a valid rank")

        if isinstance(suit, str):
            try:
                suit = self.STRING_TO_SUIT[suit.lower()]
            except KeyError:
                raise InvalidCardError(f"{suit!r} is not a valid suit") from None
        elif not isinstance(suit, int) or isinstance(suit, bool):
            raise TypeError("suit must be an integer or string")
        if suit not in self.SUIT_TO_STRING:
            raise InvalidCardError(f"{suit!r} is not a valid suit")

        object.__setattr__(self, "rank", rank)
        object.__setattr__(self, "suit", suit)

    @property
    def code(self) -> str:
        """Return the two-character code, e.g. 'As'."""
        return self.RANK_TO_STRING[self.rank] + self.SUIT_TO_STRING[self.suit]

    def __repr__(self) -> str:
        return f"({self.code})"

    @classmethod
    def from_code(cls, code: str) -> "Card":
        """Parse a two-character code, e.g. 'As' or 'td'."""
        if not isinstance(code, str):
            raise TypeError("card code must be a string")
        match = cls._CODE_RE.fullmatch(code)
        if match is None:
            raise InvalidCardError(f"invalid card code: {code!r}")
        return cls(*match.groups())

    @classmethod
    def from_repr(cls, representation: str) -> "Card":
        """Parse the parenthesized representation, e.g. '(As)'."""
        if not isinstance(representation, str):
            raise TypeError("card representation must be a string")
        match = cls.REPR_RE.fullmatch(representation)
        if match is None:
            raise InvalidCardError(f"invalid card representation: {representation!r}")
        return cls(*match.groups())
