"""Responsive card-table geometry and mouse hit-testing, independent of Tk."""

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

CARD_SIZES = ("compact", "standard", "large")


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
    """Aligned tableau columns, with four foundations at the top right."""

    def __init__(self, width: int, height: int, depths: Sequence[int],
                 face_down: Sequence[int], card_size: str = "standard",
                 *, cells: int = 0, foundations: int = 4, fit_opening: bool = False) -> None:
        self.width = width
        if card_size not in CARD_SIZES:
            raise ValueError(f"Unknown card size: {card_size}")
        self.columns = n = len(depths)
        self.cell_count = cells
        self.foundation_count = foundations
        standard = min(126, (width - 84) / (n + .9))
        if (self.cell_count or fit_opening) and card_size != "large":
            # Allow for a deep opening tableau at the normal size.
            standard = min(standard, max(68, (height - 116) / (2.8 + 6 * .63)))
        if card_size == "compact":
            self.card_width = min(96, standard * .8)
        elif card_size == "large":
            self.card_width = min(160, standard * 1.25, (width - 32 - (n - 1) * 12) / n)
        else:
            self.card_width = standard
        self.card_height = self.card_width * 1.4
        self.gap = min(max(12, min(30, self.card_width * .22)),
                       (width - 32 - self.card_width * n) / (n - 1))
        occupied = self.card_width * n + self.gap * (n - 1)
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
        return self.slot(self.columns - 5 + suit, self.top)

    def cell(self, index: int) -> Rect:
        return self.slot(index, self.top)

    def tableau(self, column: int, row: int = 0) -> Rect:
        hidden = self._face_down[column]
        y = (self.tableau_y + min(row, hidden) * self.back_step
             + max(0, row - hidden) * self.face_step)
        return self.slot(column, y)

    def targets(self) -> List[Hit]:
        hits = [
            Hit(Pile("foundation", suit), self.foundation(suit))
            for suit in range(1, self.foundation_count + 1)
        ]
        hits.extend(Hit(Pile("cell", i), self.cell(i)) for i in range(self.cell_count))
        for column in range(self.columns):
            bounds = Rect(self.x(column) - self.gap / 2, self.tableau_y - 8,
                          self.card_width + self.gap, max(0, self.height - self.tableau_y + 8))
            hits.append(Hit(Pile("tableau", column), bounds))
        return hits


class SlotLayout:
    """Overlapping rows above a centered stock and waste."""

    def __init__(self, width, height, slots, size):
        columns = 1 + max(slot["x2"] for slot in slots) / 2
        rows = max(slot["row"] for slot in slots)
        self.gap = 10
        maximum = {"compact": 86, "standard": 126, "large": 160}[size]
        fit = (height - 108) / (2.8 + rows * .71)
        if size != "large":
            maximum = min(maximum, max(58, fit * (.8 if size == "compact" else 1)))
        self.card_width = min(maximum, (width - 32 - (columns-1)*self.gap) / columns)
        self.card_height = self.card_width * 1.4
        self.width = width
        self.left = (width - columns * (self.card_width + self.gap) + self.gap) / 2
        self.top = 42 + self.card_width * rows * .71 + self.card_height + 46
        self.height = max(height, self.top + self.card_height + 20)

    def slot(self, slot):
        return Rect(self.left + slot["x2"] * (self.card_width + self.gap) / 2,
                    42 + slot["row"] * self.card_width * .71,
                    self.card_width, self.card_height)

    def stock(self):
        return Rect(self.width/2 - self.card_width - 14, self.top, self.card_width, self.card_height)

    def waste(self):
        return Rect(self.width/2 + 14, self.top, self.card_width, self.card_height)
