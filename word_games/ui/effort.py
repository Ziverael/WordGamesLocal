"""What an attempt took, in words: "9 tries, 1:23", and how far that is
from the record: "+0:12"."""

from typing import Final

from word_games.assignment.model import Effort
from word_games.i18n import gettext as _
from word_games.i18n import ngettext


NO_TIME: Final[str] = "--:--"


def format_duration(seconds: int) -> str:
    minutes, rest = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return (
        f"{hours}:{minutes:02}:{rest:02}" if hours else f"{minutes}:{rest:02}"
    )


def format_difference(seconds: int, record: int | None) -> str:
    """Less than the record is better, and shown with a minus."""
    if record is None:
        return NO_TIME
    difference = seconds - record
    sign = (
        "±" if difference == 0 else "+" if difference > 0 else "\N{MINUS SIGN}"
    )
    return f"{sign}{format_duration(abs(difference))}"


def describe_effort(effort: Effort) -> str:
    tries = ngettext("{count} try", "{count} tries", effort.tries).format(
        count=effort.tries
    )
    return _("{tries}, {time}").format(
        tries=tries, time=format_duration(effort.seconds)
    )
