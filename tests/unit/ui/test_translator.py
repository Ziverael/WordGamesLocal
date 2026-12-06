import pytest
from kivy.lang import Builder

from word_games import i18n
from word_games.i18n import Language
from word_games.ui.translator import translator


pytestmark = pytest.mark.atomic


def test_kv_text_follows_a_language_change():
    # given
    label = Builder.load_string(
        "#:import tr word_games.ui.translator.translator\n"
        "Label:\n"
        '    text: tr._("Submit")\n'
    )

    # when
    translator.language = Language.pl

    # then
    assert label.text == "Wyślij"


def test_language_change_reaches_python_text():
    # when
    translator.language = Language.pl

    # then
    assert i18n.gettext("Cancel") == "Anuluj"
