import pytest
from pytest_mock import MockerFixture

from word_games import i18n as _i18n
from word_games.i18n import Language


pytestmark = pytest.mark.atomic


@pytest.mark.parametrize(
    ("environment", "expected"),
    [
        pytest.param({"LANG": "pl_PL.UTF-8"}, Language.pl, id="lang"),
        pytest.param(
            {"LANGUAGE": "pl:en", "LANG": "en_US.UTF-8"},
            Language.pl,
            id="language-variable-first",
        ),
        pytest.param(
            {"LC_ALL": "C", "LANG": "pl_PL.UTF-8"},
            Language.pl,
            id="c-locale-skipped",
        ),
        pytest.param({"LANG": "de_DE.UTF-8"}, Language.en, id="not-offered"),
        pytest.param({"LANG": "en_GB.UTF-8"}, Language.en, id="english"),
    ],
)
def test_detect_language_reads_the_environment(
    mocker: MockerFixture, environment, expected
):
    # given
    mocker.patch.object(_i18n.locale, "getlocale", return_value=(None, None))

    # when
    language = _i18n.detect_language(environment)

    # then
    assert language == expected


@pytest.mark.parametrize(
    ("system_locale", "expected"),
    [
        pytest.param("Polish_Poland", Language.pl, id="windows"),
        pytest.param("pl_PL", Language.pl, id="posix"),
        pytest.param(None, Language.en, id="none"),
    ],
)
def test_detect_language_falls_back_to_the_system_locale(
    mocker: MockerFixture, system_locale, expected
):
    # given
    mocker.patch.object(
        _i18n.locale, "getlocale", return_value=(system_locale, None)
    )

    # when
    language = _i18n.detect_language({})

    # then
    assert language == expected


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        pytest.param(Language.en, "Submit", id="source-language"),
        pytest.param(Language.pl, "Wyślij", id="polish"),
    ],
)
def test_gettext_follows_the_active_language(language, expected):
    # given
    _i18n.activate(language)

    # when
    text = _i18n.gettext("Submit")

    # then
    assert text == expected


def test_empty_message_stays_empty():
    # given
    _i18n.activate(Language.pl)

    # when
    text = _i18n.gettext("")

    # then
    assert text == ""


@pytest.mark.parametrize(
    ("total", "expected"),
    [
        pytest.param(1, "Poprawne: 1 na 1 słowo", id="one"),
        pytest.param(3, "Poprawne: 1 z 3 słów", id="few"),
        pytest.param(5, "Poprawne: 1 z 5 słów", id="many"),
    ],
)
def test_polish_plural_follows_the_count(total, expected):
    # given
    _i18n.activate(Language.pl)

    # when
    text = _i18n.ngettext(
        "{correct} of {total} word correct",
        "{correct} of {total} words correct",
        total,
    ).format(correct=1, total=total)

    # then
    assert text == expected


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        pytest.param(1, "1 słowo nie jest", id="one"),
        pytest.param(2, "2 słowa nie są", id="few"),
        pytest.param(5, "5 słów nie jest", id="many"),
        pytest.param(12, "12 słów nie jest", id="teens-are-many"),
        pytest.param(22, "22 słowa nie są", id="twenty-two-is-few"),
    ],
)
def test_polish_has_three_plural_forms(count, expected):
    # given
    _i18n.activate(Language.pl)

    # when
    text = _i18n.ngettext(
        "{count} word is not complete. Submit anyway? {checked}",
        "{count} words are not complete. Submit anyway? {checked}",
        count,
    ).format(count=count, checked="")

    # then
    assert text.startswith(expected)
