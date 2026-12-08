"""Score gauge: a round flask that fills with liquid up to the score.

The level rises from the bottom over `FILL_SECONDS`, slowing as it settles,
while its surface waves and calms down, so it reads as liquid being poured
in. The liquid turns from the theme's border colour when empty to its
highlight, the colour of "Completed" on the Play screen, when full.

The flask is a stencil: the liquid is drawn as a wide wavy strip and only
the part inside the circle shows.
"""

from math import pi, sin
from pathlib import Path
from typing import Final

from kivy.animation import Animation
from kivy.clock import Clock, ClockEvent
from kivy.graphics import (
    Color,
    Ellipse,
    Line,
    Mesh,
    StencilPop,
    StencilPush,
    StencilUnUse,
    StencilUse,
)
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import NumericProperty, StringProperty
from kivy.uix.widget import Widget

from word_games.ui.palette import palette


FILL_SECONDS: Final = 2.0
_FRAME_SECONDS: Final = 1 / 60
_WAVE_HEIGHT: Final = 0.06
_SURFACE_SAMPLES: Final = 48

type Rgba = tuple[float, ...]


def blend_colors(start: Rgba, end: Rgba, fraction: float) -> Rgba:
    """The colour `fraction` of the way from `start` to `end`:
    0 gives `start`, 1 gives `end`.
    """
    return tuple(
        a + (b - a) * fraction for a, b in zip(start, end, strict=True)
    )


def trace_surface(level: float, elapsed: float, samples: int) -> list[float]:
    """Heights of the liquid's surface, from the left edge to the right,
    as shares of the flask's height. The waves calm down to a flat surface
    once the level settles."""
    calm = max(0.0, 1 - elapsed / FILL_SECONDS)
    # An empty or nearly empty flask has no surface to wave.
    height = _WAVE_HEIGHT * calm * min(1.0, level * 8)
    return [
        min(1.0, max(0.0, level + height * _sway(x, elapsed)))
        for x in (index / (samples - 1) for index in range(samples))
    ]


def _sway(x: float, elapsed: float) -> float:
    """Two waves running in opposite directions, so the surface rocks
    rather than slides; the result stays within -1..1."""
    return 0.6 * sin(2 * pi * 1.3 * x + 7 * elapsed) + 0.4 * sin(
        2 * pi * 2.1 * x - 11 * elapsed
    )


class ScoreGauge(Widget):
    text = StringProperty()
    detail = StringProperty()
    level = NumericProperty(0)
    elapsed = NumericProperty(FILL_SECONDS)

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._waving: ClockEvent | None = None
        self.bind(
            level=self._redraw,
            elapsed=self._redraw,
            pos=self._redraw,
            size=self._redraw,
        )
        palette.bind(theme_name=self._redraw)

    def fill_to(self, score: int, total: int) -> None:
        self.pour(score / total if total else 0, f"{score}/{total}")

    def pour(self, level: float, text: str, detail: str = "") -> None:
        """`level` is the share of the flask to fill, from 0 to 1; `detail`
        is a second, smaller row under the text."""
        self.reset()
        self.text = text
        self.detail = detail
        Animation(
            level=level,
            duration=FILL_SECONDS,
            transition="out_cubic",
        ).start(self)
        self.elapsed = 0
        self._waving = Clock.schedule_interval(self._wave, _FRAME_SECONDS)

    def reset(self) -> None:
        Animation.cancel_all(self, "level")
        if self._waving is not None:
            self._waving.cancel()
            self._waving = None
        self.level = 0
        self.elapsed = FILL_SECONDS
        self.text = ""
        self.detail = ""

    def _wave(self, dt: float) -> bool:
        self.elapsed = min(FILL_SECONDS, self.elapsed + dt)
        return self.elapsed < FILL_SECONDS

    def _redraw(self, *_args: object) -> None:
        self.canvas.before.clear()
        with self.canvas.before:
            Color(rgba=palette.surface)
            Ellipse(pos=self.pos, size=self.size)
            StencilPush()
            Ellipse(pos=self.pos, size=self.size)
            StencilUse()
            Color(rgba=self._find_liquid_colour())
            self._draw_liquid()
            StencilUnUse()
            Ellipse(pos=self.pos, size=self.size)
            StencilPop()
            # The ring takes the liquid's colour, so the gauge reads as one.
            Color(rgba=self._find_liquid_colour())
            Line(ellipse=(*self.pos, *self.size), width=dp(3))

    def _find_liquid_colour(self) -> Rgba:
        return blend_colors(palette.border, palette.highlight, self.level)

    def _draw_liquid(self) -> None:
        heights = trace_surface(self.level, self.elapsed, _SURFACE_SAMPLES)
        step = self.width / (len(heights) - 1)
        vertices: list[float] = []
        for index, height in enumerate(heights):
            x = self.x + index * step
            vertices += [
                x,
                self.y,
                0,
                0,
                x,
                self.y + height * self.height,
                0,
                0,
            ]
        Mesh(
            vertices=vertices,
            indices=list(range(len(heights) * 2)),
            mode="triangle_strip",
        )


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
