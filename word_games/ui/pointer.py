"""What counts as pointing at something."""


def is_main_press(touch: object) -> bool:
    """The left mouse button, a finger or a pen; the last two report no
    button at all. Not another mouse button, nor the wheel."""
    return getattr(touch, "button", None) in {None, "left"}
