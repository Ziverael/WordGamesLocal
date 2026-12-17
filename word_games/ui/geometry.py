"""Places and sizes on the screen, in pixels."""

from typing import NamedTuple


type Point = tuple[float, float]
type Size = tuple[float, float]


class Rect(NamedTuple):
    x: float
    y: float
    width: float
    height: float

    def holds(self, point: Point) -> bool:
        x, y = point
        return (
            self.x <= x <= self.x + self.width
            and self.y <= y <= self.y + self.height
        )
