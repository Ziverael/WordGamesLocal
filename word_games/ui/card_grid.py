"""Cards laid out in a grid as close to a square as their number allows,
each as large as fits; shared by the memory editor and the memory player.

It holds no rules. A card that is not `face_up` shows its back, and turns
over when that changes.
"""

from collections.abc import Sequence
from math import sqrt
from pathlib import Path
from typing import Final, NamedTuple

from kivy.animation import Animation
from kivy.graphics.texture import Texture
from kivy.lang import Builder
from kivy.metrics import dp, sp
from kivy.properties import (
    BooleanProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.widget import Widget

from word_games.game.memory import choose_grid
from word_games.picture import PixelData
from word_games.ui import palette  # noqa: F401  used in kv
from word_games.ui.hover import HoverBehavior


# A card is never shown larger, so its picture need not be either.
MAX_CARD_PIXELS: Final = 512
_MAX_CARD_SIDE: Final = dp(200)
_GAP: Final = dp(8)
_FLIP_SECONDS: Final = 0.25
_LARGEST_FONT: Final = sp(28)
# Of a bold letter, as shares of the font size.
_LETTER_WIDTH: Final = 0.62
_LINE_HEIGHT: Final = 1.2


class Placement(NamedTuple):
    side: float
    origins: list[tuple[float, float]]


class CardLook(NamedTuple):
    text: str = ""
    texture: Texture | None = None


def place_cards(
    origin: tuple[float, float], size: tuple[float, float], cards: int
) -> Placement:
    """Centred, with the gaps of an unfinished last row on both its sides."""
    rows, columns = choose_grid(cards)
    cell = min(size[0] / columns, size[1] / rows, _MAX_CARD_SIDE + _GAP)
    centre_x = origin[0] + size[0] / 2
    top = origin[1] + (size[1] + rows * cell) / 2
    origins = []
    for place in range(cards):
        row, column = divmod(place, columns)
        in_row = min(columns, cards - row * columns)
        origins.append(
            (
                centre_x + (column - in_row / 2) * cell + _GAP / 2,
                top - (row + 1) * cell + _GAP / 2,
            )
        )
    return Placement(max(cell - _GAP, 1), origins)


def fit_font_size(text: str, side: float) -> float:
    """The largest font in which the longest word fits the card's width
    and the whole text its area."""
    if not text:
        return _LARGEST_FONT
    room = side * 0.86
    longest = max(len(word) for word in text.split())
    by_width = room / (longest * _LETTER_WIDTH)
    by_area = sqrt(
        room * room * 0.6 / (len(text) * _LETTER_WIDTH * _LINE_HEIGHT)
    )
    return min(_LARGEST_FONT, by_width, by_area)


def build_texture(pixels: PixelData) -> Texture:
    """On the UI thread only, as everything that touches OpenGL."""
    texture = Texture.create(
        size=(pixels.width, pixels.height), colorfmt="rgba"
    )
    texture.blit_buffer(pixels.rgba, colorfmt="rgba", bufferfmt="ubyte")
    texture.flip_vertical()
    return texture


class CardView(HoverBehavior, FloatLayout):
    """`flip` goes from 0, the back, to 1, the face."""

    text = StringProperty()
    texture = ObjectProperty(None, allownone=True)
    face_up = BooleanProperty(defaultvalue=False)
    found = BooleanProperty(defaultvalue=False)
    highlighted = BooleanProperty(defaultvalue=False)
    flip = NumericProperty(0)

    # For the kv rule, which cannot import this module while it loads it.
    fit_font = staticmethod(fit_font_size)

    def on_face_up(self, _card: object, face_up: bool) -> None:  # noqa: FBT001
        Animation.cancel_all(self, "flip")
        Animation(
            flip=1 if face_up else 0,
            duration=_FLIP_SECONDS,
            transition="in_out_quad",
        ).start(self)


class CardGrid(Widget):
    def __init__(self, **kwargs: object) -> None:
        # Set before Widget.__init__, which may already apply a size.
        self.cards: list[CardView] = []
        super().__init__(**kwargs)
        self.bind(pos=self._place_cards, size=self._place_cards)

    def show_cards(self, looks: Sequence[CardLook]) -> None:
        """Keeps the cards there are, so typing a word does not rebuild a
        hundred of them."""
        while len(self.cards) > len(looks):
            self.remove_widget(self.cards.pop())
        while len(self.cards) < len(looks):
            card = CardView(size_hint=(None, None))
            self.cards.append(card)
            self.add_widget(card)
        for card, look in zip(self.cards, looks, strict=True):
            card.text, card.texture = look
        self._place_cards()

    def find_place(self, x: float, y: float) -> int | None:
        return next(
            (
                place
                for place, card in enumerate(self.cards)
                if card.collide_point(x, y)
            ),
            None,
        )

    def _place_cards(self, *_args: object) -> None:
        if not self.cards:
            return
        side, origins = place_cards(self.pos, self.size, len(self.cards))
        for card, origin in zip(self.cards, origins, strict=True):
            card.size = side, side
            card.pos = origin


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
