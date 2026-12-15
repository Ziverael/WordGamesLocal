"""Confetti and a fanfare for a full score.

The pieces fall over the whole window, above every screen, swaying and
spinning, and are removed once they have fallen out of sight.
"""

from dataclasses import dataclass, replace
from math import sin
from random import Random
from typing import Final

from kivy.base import EventLoop
from kivy.clock import Clock, ClockEvent
from kivy.graphics import Color, PopMatrix, PushMatrix, Rectangle, Rotate
from kivy.metrics import dp
from kivy.uix.widget import Widget

from word_games.constants import FRAME_SECONDS
from word_games.ui.palette import palette
from word_games.ui.sound import play_fanfare


PIECE_COUNT: Final = 140
SHOWER_SECONDS: Final = 4.0
_GRAVITY: Final = dp(260)
_TERMINAL_SPEED: Final = dp(320)
_PIECE_SIZE: Final = (dp(8), dp(14))
_COLOUR_ROLES: Final = ("highlight", "accent", "placeholder", "correct")


@dataclass(frozen=True)
class Piece:
    x: float
    y: float
    speed_x: float
    speed_y: float
    angle: float
    spin: float
    sway: float
    colour_role: str


def scatter_pieces(
    count: int, width: float, height: float, rng: Random
) -> list[Piece]:
    """Pieces start just above the window, spread across its width."""
    return [
        Piece(
            x=rng.uniform(0, width),
            y=height + rng.uniform(0, height * 0.4),
            speed_x=rng.uniform(-dp(60), dp(60)),
            speed_y=-rng.uniform(dp(40), dp(160)),
            angle=rng.uniform(0, 360),
            spin=rng.uniform(-360, 360),
            sway=rng.uniform(0, 6.28),
            colour_role=rng.choice(_COLOUR_ROLES),
        )
        for _ in range(count)
    ]


def advance_piece(piece: Piece, seconds: float) -> Piece:
    """Falls faster until air resistance caps its speed, and sways."""
    speed_y = max(-_TERMINAL_SPEED, piece.speed_y - _GRAVITY * seconds)
    sway = piece.sway + 3 * seconds
    return replace(
        piece,
        x=piece.x + (piece.speed_x + dp(40) * sin(sway)) * seconds,
        y=piece.y + speed_y * seconds,
        speed_y=speed_y,
        angle=piece.angle + piece.spin * seconds,
        sway=sway,
    )


class ConfettiShower(Widget):
    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._pieces: list[Piece] = []
        self._falling: ClockEvent | None = None
        self._left = 0.0

    def start(self) -> None:
        window = EventLoop.window
        if window is None:
            return
        width, height = window.size
        self.size = (width, height)
        # Where confetti falls needs no secure randomness.
        rng = Random()  # noqa: S311
        self._pieces = scatter_pieces(PIECE_COUNT, width, height, rng)
        self._left = SHOWER_SECONDS
        window.add_widget(self)
        self._falling = Clock.schedule_interval(self._fall, FRAME_SECONDS)

    def stop(self) -> None:
        if self._falling is not None:
            self._falling.cancel()
            self._falling = None
        if self.parent is not None:
            self.parent.remove_widget(self)

    def on_touch_down(self, _touch: object) -> bool:
        return False

    def _fall(self, seconds: float) -> bool:
        self._left -= seconds
        self._pieces = [advance_piece(piece, seconds) for piece in self._pieces]
        if self._left <= 0:
            self.stop()
            return False
        self._draw()
        return True

    def _draw(self) -> None:
        self.canvas.clear()
        width, height = _PIECE_SIZE
        with self.canvas:
            for piece in self._pieces:
                Color(rgba=getattr(palette, piece.colour_role))
                PushMatrix()
                Rotate(angle=piece.angle, origin=(piece.x, piece.y))
                Rectangle(
                    pos=(piece.x - width / 2, piece.y - height / 2),
                    size=_PIECE_SIZE,
                )
                PopMatrix()


def celebrate() -> None:
    ConfettiShower().start()
    play_fanfare()
