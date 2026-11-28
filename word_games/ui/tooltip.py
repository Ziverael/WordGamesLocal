"""Tooltips: a short text shown after the pointer rests on a widget.

The text appears only after `TOOLTIP_DELAY_SECONDS` of hovering, so moving
the pointer across a menu does not flash a tooltip over every tile, and it
goes as soon as the pointer leaves. It is drawn on the window, above every
screen, below its widget, or above it when there is no room below, and
always inside the window.

`TooltipBehavior` builds on `HoverBehavior` and must be listed before it.
It watches `hovered` with `bind` rather than `on_hovered`, so a widget can
still react to hovering in its own `on_hovered`, as `Tile` does.
"""

from pathlib import Path
from typing import Final, NamedTuple

from kivy.clock import Clock
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import StringProperty
from kivy.uix.label import Label
from kivy.uix.widget import Widget


TOOLTIP_DELAY_SECONDS: Final = 1.0
_GAP: Final = dp(8)
_MARGIN: Final = dp(8)

type Size = tuple[float, float]
type Point = tuple[float, float]


class Rect(NamedTuple):
    x: float
    y: float
    width: float
    height: float


class Tooltip(Label): ...


class TooltipBehavior:
    tooltip = StringProperty()

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._shown: Tooltip | None = None
        self._show_later = Clock.create_trigger(
            self._show_tooltip, TOOLTIP_DELAY_SECONDS
        )
        self.bind(hovered=self._follow_hover)  # type: ignore[attr-defined]

    def _follow_hover(self, _widget: Widget, hovered: bool) -> None:  # noqa: FBT001
        if hovered and self.tooltip:
            self._show_later()
        else:
            self._show_later.cancel()
            self._hide_tooltip()

    def _show_tooltip(self, *_args: object) -> None:
        widget: Widget = self  # type: ignore[assignment]
        window = widget.get_root_window()
        if window is None or self._shown is not None:
            return
        tooltip = Tooltip(text=self.tooltip)
        tooltip.texture_update()
        tooltip.pos = place_tooltip(
            Rect(*widget.to_window(*widget.pos), *widget.size),
            tooltip.size,
            window.size,
        )
        window.add_widget(tooltip)
        self._shown = tooltip

    def _hide_tooltip(self) -> None:
        if self._shown is not None and self._shown.parent is not None:
            self._shown.parent.remove_widget(self._shown)
        self._shown = None


def place_tooltip(anchor: Rect, size: Size, window_size: Size) -> Point:
    width, height = size
    window_width, window_height = window_size
    centred_x = anchor.x + (anchor.width - width) / 2
    x = min(max(centred_x, _MARGIN), window_width - width - _MARGIN)
    below = anchor.y - _GAP - height
    if below >= _MARGIN:
        return x, below
    above = anchor.y + anchor.height + _GAP
    return x, min(above, window_height - height - _MARGIN)


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
