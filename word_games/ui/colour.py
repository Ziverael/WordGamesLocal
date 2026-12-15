"""Colours as Kivy draws them: shares from 0 to 1 of red, green, blue and
opacity. The colours of the themes are in `word_games.ui.theme`."""

type Rgba = tuple[float, ...]


def blend_colors(start: Rgba, end: Rgba, fraction: float) -> Rgba:
    """The colour `fraction` of the way from `start` to `end`:
    0 gives `start`, 1 gives `end`.
    """
    return tuple(
        a + (b - a) * fraction for a, b in zip(start, end, strict=True)
    )
