"""The outline of a piece: a rounded card, or half of a puzzle.

Every knob and every socket is the same, so no two pieces look as if they
belonged together. The knob reaches out of the piece, into the socket of the
one on its right.
"""

from enum import StrEnum, auto
from math import acos, cos, pi, sin
from typing import Final

from word_games.ui.geometry import Point, Size


# How far the middle of the knob's circle lies outside, in its radii.
_KNOB_REACH: Final = 0.55
_CORNER_POINTS: Final = 6
_KNOB_POINTS: Final = 24


class PieceEdge(StrEnum):
    plain = auto()
    knob = auto()
    socket = auto()


def measure_knob(radius: float) -> float:
    """How far the knob reaches out, and the socket in."""
    return radius * (1 + _KNOB_REACH)


def trace_outline(
    size: Size, corner: float, edge: PieceEdge, radius: float
) -> list[Point]:
    """Against the clock, from the bottom left corner."""
    width, height = size
    knob = _trace_knob(height, radius)
    return [
        *_trace_corner((corner, corner), corner, pi),
        *_trace_corner((width - corner, corner), corner, 1.5 * pi),
        *([(width + x, y) for x, y in knob] if edge is PieceEdge.knob else []),
        *_trace_corner((width - corner, height - corner), corner, 0),
        *_trace_corner((corner, height - corner), corner, 0.5 * pi),
        *(reversed(knob) if edge is PieceEdge.socket else []),
    ]


def _trace_corner(middle: Point, radius: float, start: float) -> list[Point]:
    return [
        (
            middle[0] + radius * cos(start + step / _CORNER_POINTS * pi / 2),
            middle[1] + radius * sin(start + step / _CORNER_POINTS * pi / 2),
        )
        for step in range(_CORNER_POINTS + 1)
    ]


def _trace_knob(height: float, radius: float) -> list[Point]:
    """Upwards, beside an edge at x = 0."""
    widest = acos(-_KNOB_REACH)
    angles = [
        widest * (2 * step / _KNOB_POINTS - 1)
        for step in range(_KNOB_POINTS + 1)
    ]
    return [
        (
            radius * (_KNOB_REACH + cos(angle)),
            height / 2 + radius * sin(angle),
        )
        for angle in angles
    ]
