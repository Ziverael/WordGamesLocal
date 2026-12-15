"""Widgets shared by the screens. Their layout is in `widgets.kv`.

`icons` and `palette` are imported here although only `widgets.kv` uses
them: PyInstaller bundles what Python imports and cannot see a `.kv`
import.
"""

from collections.abc import Callable
from functools import partial
from math import cos, pi, sin
from pathlib import Path
from typing import Final

from kivy.animation import Animation
from kivy.core.text import Label as CoreLabel
from kivy.graphics import Color, Line
from kivy.graphics.texture import Texture
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    ListProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.uix.behaviors import ButtonBehavior, FocusBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.image import Image
from kivy.uix.label import Label
from kivy.uix.modalview import ModalView
from kivy.uix.scrollview import ScrollView
from kivy.uix.splitter import Splitter
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget

from word_games.ui import icons, palette  # noqa: F401
from word_games.ui.cursor import CursorShape
from word_games.ui.hover import HoverBehavior
from word_games.ui.keyboard import find_focused_widget, is_ctrl_held
from word_games.ui.tooltip import TooltipBehavior


_POP_UP_SCALE: Final = 1.2
_POP_UP_TILT_DEGREES: Final = 20
_SETTLE_SECONDS: Final = 0.15
_GEAR_TEETH: Final = 8
# Kivy names the wheel after the content's movement: "scrolldown" is the
# wheel turned away from the user, which zooms in.
_ZOOM_WHEEL: Final[dict[str, int]] = {"scrolldown": 1, "scrollup": -1}
_CONFIRM_KEYS: Final = frozenset({"enter", "numpadenter"})


def build_pop_up_animation() -> Animation:
    """Played once: grow, rock left-right-left, then stay grown.

    The tile shrinks back only when the hover ends (see `Tile.on_hovered`).
    """
    step = partial(Animation, transition="in_out_quad")
    return (
        step(scale=_POP_UP_SCALE, duration=0.1)
        + step(rotation=_POP_UP_TILT_DEGREES, duration=0.06)
        + step(rotation=-_POP_UP_TILT_DEGREES, duration=0.06)
        + step(rotation=_POP_UP_TILT_DEGREES, duration=0.06)
        + step(rotation=0, duration=0.1)
    )


class Tile(TooltipBehavior, HoverBehavior, ButtonBehavior, BoxLayout):
    title = StringProperty()
    icon = StringProperty()
    scale = NumericProperty(1)
    rotation = NumericProperty(0)

    def on_hovered(self, _tile: "Tile", hovered: bool) -> None:  # noqa: FBT001
        Animation.cancel_all(self, "scale", "rotation")
        if hovered:
            self._draw_above_siblings()
            build_pop_up_animation().start(self)
        else:
            Animation(scale=1, rotation=0, duration=_SETTLE_SECONDS).start(self)

    def _draw_above_siblings(self) -> None:
        """A waving tile overlaps its neighbours. Moving its canvas to the
        end of the parent's canvas changes the drawing order only; moving
        the widget itself would change its place in the grid.
        """
        if self.parent is None:
            return
        self.parent.canvas.remove(self.canvas)
        self.parent.canvas.add(self.canvas)


class BackButton(HoverBehavior, ButtonBehavior, Widget):
    pass


class GearButton(HoverBehavior, ButtonBehavior, Widget):
    """A gear drawn as a ring with square teeth, in the given colour."""

    color = ColorProperty()

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self.bind(pos=self._redraw, size=self._redraw, color=self._redraw)

    def _redraw(self, *_args: object) -> None:
        radius = min(self.width, self.height) * 0.3
        self.canvas.clear()
        with self.canvas:
            Color(rgba=self.color)
            Line(
                circle=(self.center_x, self.center_y, radius * 0.62),
                width=radius * 0.24,
            )
            for tooth in range(_GEAR_TEETH):
                self._draw_tooth(2 * pi * tooth / _GEAR_TEETH, radius)

    def _draw_tooth(self, angle: float, radius: float) -> None:
        reach_x, reach_y = cos(angle) * radius, sin(angle) * radius
        Line(
            points=[
                self.center_x + reach_x * 0.86,
                self.center_y + reach_y * 0.86,
                self.center_x + reach_x,
                self.center_y + reach_y,
            ],
            width=radius * 0.17,
            cap="square",
        )


class HomeHeader(BoxLayout):
    """Top bar of a client's first screen: its title and the settings gear."""

    title = StringProperty()

    __events__ = ("on_settings_pressed",)

    def on_settings_pressed(self) -> None:
        pass


class TextField(HoverBehavior, TextInput):
    """A text input that shows the text cursor while the mouse is over it.

    Its look comes from the `<TextInput>` rule in `widgets.kv`. A `marker`,
    such as the letter of a quiz option, stands inside the field on its
    left, so that marked and unmarked fields start at the same edge.
    """

    cursor_shape = CursorShape.text
    marker = StringProperty()
    marker_texture = ObjectProperty(None, allownone=True)
    marker_width = NumericProperty()

    def on_marker(self, *_args: object) -> None:
        """Drawn as a texture: a text input clears its own canvas, and
        with it any child widget, whenever it redraws its text."""
        self.marker_texture = (
            render_text(self.marker, self.font_size, bold=True)
            if self.marker
            else None
        )
        self.marker_width = (
            self.marker_texture.width + dp(8) if self.marker_texture else 0
        )


class HideableBehavior:
    """Mixin for a layout that is hidden by shrinking it to nothing.

    What is inside keeps its size and reaches out over the neighbours, and
    Kivy lets a disabled widget swallow the clicks on it. So while not
    `shown`, every click is let through to what is really seen there.
    """

    shown = BooleanProperty(defaultvalue=True)

    def on_touch_down(self, touch: object) -> bool:
        return self.shown and bool(super().on_touch_down(touch))  # type: ignore[misc]


class HideableBox(HideableBehavior, BoxLayout):
    pass


class HideableFloat(HideableBehavior, FloatLayout):
    pass


class RemoveMark(TooltipBehavior, HoverBehavior, ButtonBehavior, Widget):
    """A small round × on the corner of what it removes; `tooltip` names
    what that is. Drawn in `widgets.kv`."""


class SearchField(TextField):
    """A text field with a magnifying glass, drawn in `widgets.kv`."""


class PillButton(HoverBehavior, ButtonBehavior, Label):
    """`fitted_texts`: every text the button may show; it keeps the width
    of the widest, so that what stands next to it does not shift."""

    selected = BooleanProperty(defaultvalue=False)
    primary = BooleanProperty(defaultvalue=False)
    fitted_texts = ListProperty()
    fitted_width = NumericProperty()

    def on_fitted_texts(self, *_args: object) -> None:
        self.fitted_width = max(
            (
                measure_text_width(text, self.font_size, bold=self.bold)
                for text in self.fitted_texts
            ),
            default=0,
        )


def measure_text_width(text: str, font_size: float, *, bold: bool) -> float:
    return float(render_text(text, font_size, bold=bold).width)


def render_text(text: str, font_size: float, *, bold: bool) -> Texture:
    """In white, to be tinted by the canvas colour it is drawn with."""
    label = CoreLabel(text=text, font_size=font_size, bold=bold)
    label.refresh()
    return label.texture


class IconButton(HoverBehavior, ButtonBehavior, Image):
    icon = StringProperty()
    selected = BooleanProperty(defaultvalue=False)


class ScreenHeader(BoxLayout):
    title = StringProperty()


class PanelDivider(HoverBehavior, ButtonBehavior, Widget):
    """The strip of a `SidePanel` the player drags; drawn in `widgets.kv`."""

    cursor_shape = CursorShape.pointer


class SidePanel(Splitter):
    """A panel beside the main content, resized by dragging its divider.

    A double click on the divider folds the panel away, and another brings
    it back at the width it had.
    """

    # The width a fold returns to. Set it in kv: the kv rule's width is
    # applied after __init__, so it cannot be read there.
    unfolded_width = NumericProperty(0)

    def __init__(self, **kwargs: object) -> None:
        kwargs.setdefault("strip_cls", PanelDivider)
        super().__init__(**kwargs)

    @property
    def is_folded(self) -> bool:
        return self.width <= self.strip_size

    def strip_down(self, instance: Widget, touch: object) -> bool:
        if not instance.collide_point(*touch.pos):  # type: ignore[attr-defined]
            return False
        if touch.is_double_tap:  # type: ignore[attr-defined]
            self.toggle()
            return True
        return bool(super().strip_down(instance, touch))

    def toggle(self) -> None:
        if self.is_folded:
            self.width = self.unfolded_width or self.max_size
        else:
            self.unfolded_width = self.width
            self.width = self.strip_size


class FramedScrollView(ScrollView):
    """Scrolls content larger than itself, with bars wide enough to grab,
    and a frame shown only while the content does not fit, so the player
    sees that more lies beyond its edges.

    Ctrl with the mouse wheel does not scroll: it fires `on_zoom` with +1
    or -1, for the content to grow or shrink. The wheel reaches the
    ScrollView before its content, so it is caught here.
    """

    overflowing = BooleanProperty(defaultvalue=False)

    __events__ = ("on_zoom",)

    def on_zoom(self, steps: int) -> None: ...

    def on_scroll_start(
        self,
        touch: object,
        check_children: bool = True,  # noqa: FBT001, FBT002  Kivy signature
    ) -> bool:
        steps = _ZOOM_WHEEL.get(getattr(touch, "button", ""), 0)
        if steps and is_ctrl_held() and self.collide_point(*touch.pos):  # type: ignore[attr-defined]
            self.dispatch("on_zoom", steps)
            return True
        return bool(super().on_scroll_start(touch, check_children))


def scroll_into_view(scroll: ScrollView, widget: Widget) -> None:
    """Content that fits stays where it is: Kivy would push it down to the
    bottom of the view."""
    if scroll.children and scroll.children[0].height > scroll.height:
        scroll.scroll_to(widget)


class ConfirmPrompt(FocusBehavior, ModalView):
    """Asks before something that cannot be undone; `on_confirm` fires only
    when the teacher or student confirms.

    While open, the prompt holds the keyboard, so no key reaches the screen
    beneath: Enter confirms and Esc cancels. Cancelling gives the keyboard
    back to the widget that had it, so typing carries on where it was. Its
    clicks are its own and do not take the keyboard from that widget.
    """

    message = StringProperty()
    confirm_text = StringProperty("OK")

    __events__ = ("on_confirm",)

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        self._returns_focus_to: FocusBehavior | None = None

    def on_confirm(self) -> None: ...

    def open(self, *args: object, **kwargs: object) -> None:
        self._returns_focus_to = find_focused_widget()
        super().open(*args, **kwargs)

    def on_open(self) -> None:
        """The keyboard is taken once open, not in `open`: a prompt opened
        by a click opens while that click is released, and Kivy then takes
        the keyboard from whatever holds it."""
        self.focus = True

    def confirm(self) -> None:
        self._returns_focus_to = None
        self.dispatch("on_confirm")
        self.dismiss()

    def on_dismiss(self) -> None:
        self.focus = False
        if self._returns_focus_to is not None:
            self._returns_focus_to.focus = True
            self._returns_focus_to = None

    def keyboard_on_key_down(
        self,
        _window: object,
        keycode: tuple[int, str],
        _text: str,
        _modifiers: list[str],
    ) -> bool:
        if keycode[1] in _CONFIRM_KEYS:
            self.confirm()
            return True
        # Esc goes on to ModalView, which cancels.
        return keycode[1] != "escape"

    def keyboard_on_key_up(
        self, _window: object, _keycode: tuple[int, str]
    ) -> bool:
        """Kivy lets go of the keyboard when Esc is released, but the Esc
        that opened the prompt is released while it is open."""
        return True

    def on_touch_down(self, touch: object) -> bool:
        FocusBehavior.ignored_touch.append(touch)
        # Past FocusBehavior: a click outside the prompt must still reach
        # ModalView, which cancels on it.
        return bool(super(FocusBehavior, self).on_touch_down(touch))


def ask_to_confirm(
    message: str, confirm_text: str, action: Callable[[], None]
) -> ConfirmPrompt:
    """Opens a prompt that runs `action` only when confirmed. The prompt is
    returned so the caller can follow its dismissal."""
    prompt = ConfirmPrompt(message=message, confirm_text=confirm_text)
    prompt.bind(on_confirm=lambda _prompt: action())
    prompt.open()
    return prompt


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
