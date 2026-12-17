"""Where the pieces of a matching game lie, for any state of the game.

Everything is measured from the top left corner, downwards, so a longer
board leaves what is above it in place; the board turns it into Kivy's
upward direction. In units of one dp, given as `unit`.

Side by side, targets are the left column and cards the right one, and
a matched pair meets in the middle, in the row of its target. In the other
layouts the pile lies at the top of what is seen of the board, so it stays
at hand however far the board is scrolled, with the targets under it.
"""

from typing import Final, NamedTuple

from word_games.game.matching import MatchingLayout
from word_games.game.matching_play import (
    MatchingAttempt,
    MatchingSheet,
    list_placed,
)
from word_games.game.model import ItemId
from word_games.ui.geometry import Rect


_MARGIN: Final = 10
_ROW_GAP: Final = 14
_COLUMN_GAP: Final = 20
_STACK_GAP: Final = 6
_MAX_WIDTH: Final = 280
_MIN_CELL_WIDTH: Final = 180
# How far each card shows from under the one above it, and how many do.
_PILE_STEP: Final = 4
_PILE_DEPTH: Final = 3


class Frame(NamedTuple):
    """What the board has to work with. `scrolled` is how much of it is
    hidden above the part that is seen."""

    width: float
    piece_height: float
    unit: float = 1
    scrolled: float = 0


class Arrangement(NamedTuple):
    """`zones` are where a card can be dropped, `slots` the empty places
    drawn under the targets."""

    pieces: dict[ItemId, Rect]
    zones: dict[ItemId, Rect]
    slots: list[Rect]
    height: float
    pile_panel: Rect | None = None


def measure_piece_width(
    sheet: MatchingSheet, width: float, unit: float = 1
) -> float:
    if sheet.layout is MatchingLayout.side_by_side:
        room = (width - 2 * (_COLUMN_GAP + _MARGIN) * unit) / 4
        return min(room, _MAX_WIDTH * unit)
    columns = _count_columns(sheet, width, unit)
    gaps = (columns - 1) * _COLUMN_GAP * unit
    room = (width - 2 * _MARGIN * unit - gaps) / columns
    return min(room, _MAX_WIDTH * unit)


def arrange(
    sheet: MatchingSheet, attempt: MatchingAttempt, frame: Frame
) -> Arrangement:
    if sheet.layout is MatchingLayout.side_by_side:
        return _arrange_columns(sheet, attempt, frame)
    return _arrange_under_pile(sheet, attempt, frame)


def _arrange_columns(
    sheet: MatchingSheet, attempt: MatchingAttempt, frame: Frame
) -> Arrangement:
    unit, height = frame.unit, frame.piece_height
    width = measure_piece_width(sheet, frame.width, unit)
    middle = frame.width / 2
    rows = {
        item.item_id: _MARGIN * unit + row * (height + _ROW_GAP * unit)
        for column in (sheet.targets, sheet.cards)
        for row, item in enumerate(column)
    }
    matched = set(attempt.placed.values())
    targets = {
        item.item_id: Rect(
            middle - width if item.item_id in matched else _MARGIN * unit,
            rows[item.item_id],
            width,
            height,
        )
        for item in sheet.targets
    }
    far_right = frame.width - width - _MARGIN * unit
    cards = {
        item.item_id: Rect(middle, rows[place], width, height)
        if (place := attempt.placed.get(item.item_id)) is not None
        else Rect(far_right, rows[item.item_id], width, height)
        for item in sheet.cards
    }
    return Arrangement(
        pieces={**targets, **cards},
        zones={
            target: spot._replace(width=2 * width)
            if target in matched
            else spot
            for target, spot in targets.items()
        },
        slots=[],
        height=max(rows.values()) + height + _MARGIN * unit,
    )


def _arrange_under_pile(
    sheet: MatchingSheet, attempt: MatchingAttempt, frame: Frame
) -> Arrangement:
    unit, height = frame.unit, frame.piece_height
    width = measure_piece_width(sheet, frame.width, unit)
    columns = _count_columns(sheet, frame.width, unit)
    step = width + _COLUMN_GAP * unit
    left = (frame.width - columns * step + _COLUMN_GAP * unit) / 2
    panel_height = height + (_PILE_DEPTH * _PILE_STEP + 2 * _MARGIN) * unit
    pieces: dict[ItemId, Rect] = {}
    zones: dict[ItemId, Rect] = {}
    slots: list[Rect] = []
    top = panel_height + _ROW_GAP * unit
    for start in range(0, len(sheet.targets), columns):
        row = [item.item_id for item in sheet.targets[start : start + columns]]
        places = max(_count_places(sheet, attempt, target) for target in row)
        row_height = (places + 1) * height + places * _STACK_GAP * unit
        for column, target in enumerate(row):
            zone = Rect(left + column * step, top, width, row_height)
            zones[target] = zone
            spots = [
                zone._replace(
                    y=top + place * (height + _STACK_GAP * unit), height=height
                )
                for place in range(_count_places(sheet, attempt, target) + 1)
            ]
            held = [target, *list_placed(attempt, target)]
            pieces.update(zip(held, spots, strict=False))
            slots.extend(spots[len(held) :])
        top += row_height + _ROW_GAP * unit
    panel = Rect(0, frame.scrolled, frame.width, panel_height)
    return Arrangement(
        pieces={**pieces, **_stack_pile(attempt, panel, width, frame)},
        zones=zones,
        slots=slots,
        height=top,
        pile_panel=panel,
    )


def _stack_pile(
    attempt: MatchingAttempt, panel: Rect, width: float, frame: Frame
) -> dict[ItemId, Rect]:
    return {
        card: Rect(
            (frame.width - width) / 2 + shift,
            panel.y + _MARGIN * frame.unit + shift,
            width,
            frame.piece_height,
        )
        for depth, card in enumerate(attempt.pile)
        for shift in (min(depth, _PILE_DEPTH) * _PILE_STEP * frame.unit,)
    }


def _count_places(
    sheet: MatchingSheet, attempt: MatchingAttempt, target: ItemId
) -> int:
    """A category always has room for one card more."""
    return 1 if sheet.takes_one_card else len(list_placed(attempt, target)) + 1


def _count_columns(sheet: MatchingSheet, width: float, unit: float) -> int:
    room = width - 2 * _MARGIN * unit + _COLUMN_GAP * unit
    fitting = int(room // ((_MIN_CELL_WIDTH + _COLUMN_GAP) * unit))
    return max(1, min(fitting, len(sheet.targets)))
