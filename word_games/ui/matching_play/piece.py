"""One piece on the board: a target or a card, with its text.

The outline is drawn from the corner of the piece and then moved with it, so
sliding a piece across the board costs no new drawing.
"""

from kivy.core.text import Label as CoreLabel
from kivy.graphics import (
    Color,
    InstructionGroup,
    Line,
    Mesh,
    PopMatrix,
    PushMatrix,
    Translate,
)
from kivy.graphics.tesselator import Tesselator
from kivy.metrics import dp, sp
from kivy.properties import (
    BooleanProperty,
    ColorProperty,
    NumericProperty,
    OptionProperty,
    StringProperty,
)
from kivy.uix.widget import Widget

from word_games.ui.hover import HoverBehavior
from word_games.ui.matching_play.outline import (
    PieceEdge,
    measure_knob,
    trace_outline,
)


FONT_SIZE = sp(15)
_PADDING = dp(12)
_MIN_HEIGHT = dp(48)
_CORNER = dp(8)
_KNOB_RADIUS = dp(10)


def measure_piece_height(texts: list[str], width: float) -> float:
    """The same for every piece, so that none gives itself away."""
    return max(_MIN_HEIGHT, *(_measure_text(text, width) for text in texts))


def _measure_text(text: str, width: float) -> float:
    # Room for a socket, also in a piece without one.
    room = width - 2 * _PADDING - measure_knob(_KNOB_RADIUS)
    label = CoreLabel(
        text=text, font_size=FONT_SIZE, bold=True, text_size=(room, None)
    )
    label.refresh()
    return float(label.texture.height) + _PADDING


class PieceView(Widget):
    """`mark` is "", "right" or "wrong"."""

    text = StringProperty()
    edge = OptionProperty(PieceEdge.plain, options=list(PieceEdge))
    is_card = BooleanProperty(defaultvalue=False)
    picked = BooleanProperty(defaultvalue=False)
    active = BooleanProperty(defaultvalue=False)
    mark = StringProperty()
    fill = ColorProperty()
    border = ColorProperty()
    border_width = NumericProperty(1)
    socket = NumericProperty(0)

    def __init__(self, **kwargs: object) -> None:
        super().__init__(**kwargs)
        with self.canvas.before:
            PushMatrix()
            self._move = Translate(*self.pos)
            self._fill = Color(rgba=self.fill)
            self._body = InstructionGroup()
            self._border = Color(rgba=self.border)
            self._outline = Line(close=True, joint="round")
            PopMatrix()
        self.bind(
            pos=self._follow_place,
            size=self._draw_outline,
            edge=self._draw_outline,
            fill=self._paint,
            border=self._paint,
            border_width=self._paint,
        )
        self._draw_outline()
        self._paint()

    def _follow_place(self, *_args: object) -> None:
        self._move.xy = self.pos

    def _paint(self, *_args: object) -> None:
        self._fill.rgba = self.fill
        self._border.rgba = self.border
        self._outline.width = self.border_width

    def _draw_outline(self, *_args: object) -> None:
        outline = [
            coordinate
            for point in trace_outline(
                self.size, _CORNER, self.edge, _KNOB_RADIUS
            )
            for coordinate in point
        ]
        shape = Tesselator()
        shape.add_contour(outline)
        shape.tesselate()
        self._body.clear()
        # A piece with a socket is not convex, so it takes several shapes.
        for vertices, indices in shape.meshes:
            self._body.add(
                Mesh(vertices=vertices, indices=indices, mode="triangle_fan")
            )
        self._outline.points = outline
        self.socket = (
            measure_knob(_KNOB_RADIUS) if self.edge == PieceEdge.socket else 0
        )


class MovablePiece(HoverBehavior, PieceView):
    """Shows a hand: this one can be taken."""
