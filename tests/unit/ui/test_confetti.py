from random import SystemRandom

import pytest

from word_games.ui import confetti as _confetti


pytestmark = pytest.mark.atomic


def piece(speed_y: float = 0.0) -> _confetti.Piece:
    return _confetti.Piece(
        x=100,
        y=500,
        speed_x=0,
        speed_y=speed_y,
        angle=0,
        spin=90,
        sway=0,
        colour_role="accent",
    )


def test_piece_falls_and_spins():
    # when
    moved = _confetti.advance_piece(piece(), 0.5)

    # then
    assert (moved.y < 500, moved.angle) == (True, 45)


def test_falling_speed_is_capped():
    # when
    moved = _confetti.advance_piece(piece(speed_y=-10_000), 1)

    # then
    assert moved.speed_y == -_confetti._TERMINAL_SPEED


def test_pieces_start_above_the_window():
    # when
    pieces = _confetti.scatter_pieces(50, 800, 600, SystemRandom())

    # then
    assert (
        len(pieces),
        all(0 <= p.x <= 800 and p.y >= 600 for p in pieces),
    ) == (50, True)
