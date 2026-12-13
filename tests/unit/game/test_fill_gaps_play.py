import pytest

from word_games.error import InvalidGameContentError
from word_games.game import fill_gaps_play as _fill_gaps_play
from word_games.game.fill_gaps_play import GapMark, GapPiece, OpenSentence


pytestmark = pytest.mark.atomic


def describe(sentence: OpenSentence) -> list[str]:
    """Chunks as text, with each gap as its id in braces."""
    return [
        "".join(
            f"{{{piece.gap}}}" if isinstance(piece, GapPiece) else piece.text
            for piece in chunk
        )
        for chunk in _fill_gaps_play.split_into_chunks(sentence)
    ]


@pytest.mark.parametrize(
    ("segments", "expected"),
    [
        pytest.param(["I ", " home."], ["I", "{s-0}", "home."], id="spaces"),
        pytest.param(["Go ", ", now"], ["Go", "{s-0},", "now"], id="comma"),
        pytest.param(["un", "ly"], ["un{s-0}ly"], id="inside-a-word"),
        pytest.param(["", " ", ""], ["{s-0}", "{s-1}"], id="only-gaps"),
        pytest.param(["", ""], ["{s-0}"], id="gap-alone"),
        pytest.param(
            ["a" * 70, ""],
            ["a" * 30, "a" * 30, "a" * 10 + "{s-0}"],
            id="endless-word-is-broken",
        ),
    ],
)
def test_lines_break_only_at_spaces(segments, expected):
    # given
    sentence = OpenSentence(item_id="s", segments=segments)

    # when
    chunks = describe(sentence)

    # then
    assert chunks == expected


@pytest.mark.parametrize(
    "sentences",
    [
        pytest.param([], id="none"),
        pytest.param([{"item_id": "s", "segments": ["a"]}], id="no-gap"),
        pytest.param(
            [{"item_id": "s", "segments": ["a", "b"]}] * 2, id="same-id"
        ),
        pytest.param(
            [{"item_id": "s", "segments": ["a", "b"], "answers": ["x"]}],
            id="with-answers",
        ),
        pytest.param(
            [{"item_id": f"s{n}", "segments": ["a"] * 60} for n in range(2)],
            id="too-many-gaps",
        ),
        pytest.param(
            [{"item_id": "s", "segments": ["a" * 501, ""]}], id="too-long"
        ),
    ],
)
def test_invalid_public_content_is_refused(sentences):
    # when / then
    with pytest.raises(InvalidGameContentError):
        _fill_gaps_play.load_exercise({"sentences": sentences})


@pytest.mark.parametrize(
    ("gap", "text", "expected"),
    [
        pytest.param("s-0", "go", GapMark.correct, id="correct"),
        pytest.param("s-1", "gone", GapMark.wrong, id="wrong"),
        pytest.param("s-1", "  ", GapMark.empty, id="only-spaces"),
        pytest.param("s-1", "", GapMark.empty, id="empty"),
    ],
)
def test_gap_is_marked(gap, text, expected):
    # when
    mark = _fill_gaps_play.mark_gap(gap, text, frozenset({"s-0"}))

    # then
    assert mark == expected
