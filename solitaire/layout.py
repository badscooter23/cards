"""Responsive card-table geometry and mouse hit-testing, independent of Tk."""

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    def contains(self, x: float, y: float) -> bool:
        return self.x <= x <= self.x + self.width and self.y <= y <= self.y + self.height


@dataclass(frozen=True)
class Pile:
    kind: str
    index: int = 0


@dataclass(frozen=True)
class Hit:
    pile: Pile
    bounds: Rect
    count: int = 1


def hit_test(hits: Sequence[Hit], x: float, y: float) -> Optional[Hit]:
    """Return the topmost hit, in the reverse of the drawing order."""
    return next((hit for hit in reversed(hits) if hit.bounds.contains(x, y)), None)


class TableLayout:
    """Seven aligned columns and the four top-row foundation slots."""

    def __init__(self, width: int, height: int, depths: Sequence[int],
                 face_down: Sequence[int]) -> None:
        self.width = width
        self.card_width = min(126, (width - 84) / 7.9)
        self.card_height = self.card_width * 1.4
        self.gap = max(12, min(30, self.card_width * .22))
        occupied = self.card_width * 7 + self.gap * 6
        if occupied > width - 32:
            self.gap = (width - 32 - self.card_width * 7) / 6
            occupied = self.card_width * 7 + self.gap * 6
        self.left = (width - occupied) / 2
        self.top = 36
        self.tableau_y = self.top + self.card_height + 60
        self.back_step = max(12, min(21, self.card_height * .12))
        available = max(42, height - self.tableau_y - self.card_height - 18)
        # The large card index is stacked vertically (rank above suit).
        # Leave both fully exposed instead of hiding the suit under a card.
        # Scroll long runs rather than compressing beyond this limit.
        minimum_step = max(30, self.card_width * .63)
        self.face_step = max(minimum_step, self.card_width * .70)
        for depth, hidden in zip(depths, face_down):
            visible_steps = max(0, depth - hidden - 1)
            if visible_steps:
                self.face_step = min(self.face_step, max(minimum_step,
                    (available - hidden * self.back_step) / visible_steps))
        self._face_down = tuple(face_down)
        bottom = max(
            self.tableau(col, max(0, depth - 1)).y + self.card_height
            for col, depth in enumerate(depths)
        )
        self.height = max(height, bottom + 18)

    def x(self, column: int) -> float:
        return self.left + column * (self.card_width + self.gap)

    def slot(self, column: int, y: float) -> Rect:
        return Rect(self.x(column), y, self.card_width, self.card_height)

    def stock(self) -> Rect:
        return self.slot(0, self.top)

    def waste(self) -> Rect:
        return self.slot(1, self.top)

    def foundation(self, suit: int) -> Rect:
        return self.slot(suit + 2, self.top)

    def tableau(self, column: int, row: int = 0) -> Rect:
        hidden = self._face_down[column]
        y = (self.tableau_y + min(row, hidden) * self.back_step
             + max(0, row - hidden) * self.face_step)
        return self.slot(column, y)

    def targets(self) -> List[Hit]:
        hits = [
            Hit(Pile("foundation", suit), self.foundation(suit))
            for suit in range(1, 5)
        ]
        for column in range(7):
            bounds = Rect(self.x(column) - self.gap / 2, self.tableau_y - 8,
                          self.card_width + self.gap, max(0, self.height - self.tableau_y + 8))
            hits.append(Hit(Pile("tableau", column), bounds))
        return hits
