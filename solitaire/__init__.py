"""Solitaire games built on the independent cards library."""

from .klondike import IllegalMoveError, Klondike

__all__ = ["Klondike", "IllegalMoveError"]
