import re
from pathlib import Path

import pytest
from babel.messages.catalog import Catalog
from babel.messages.extract import extract_from_dir
from babel.messages.pofile import read_po

import word_games
from word_games.i18n import DOMAIN, LOCALE_DIR, SOURCE_LANGUAGE, Language


pytestmark = pytest.mark.atomic

SOURCE_DIR = Path(word_games.__file__).parent
# The same as babel.cfg, which `just translations` uses.
METHOD_MAP = [("**.py", "python"), ("**.kv", "python")]
TRANSLATED = [language for language in Language if language != SOURCE_LANGUAGE]

type MessageId = str | tuple[str, ...]


def extract_messages() -> set[MessageId]:
    return {
        message
        for _file, _line, message, _comments, _context in extract_from_dir(
            str(SOURCE_DIR), METHOD_MAP
        )
    }


def read_catalog(language: Language) -> Catalog:
    path = LOCALE_DIR / language / "LC_MESSAGES" / f"{DOMAIN}.po"
    with path.open("rb") as file:
        return read_po(file)


def is_translated(catalog: Catalog, message: MessageId) -> bool:
    """Present, with every plural form filled in, and not marked fuzzy:
    gettext ignores a fuzzy translation."""
    entry = catalog.get(message)
    if entry is None or entry.fuzzy:
        return False
    forms = entry.string if isinstance(entry.string, tuple) else (entry.string,)
    return all(forms)


def find_fields(text: str) -> set[str]:
    return set(re.findall(r"\{(\w+)", text))


@pytest.mark.parametrize("language", TRANSLATED)
def test_every_marked_message_is_translated(language):
    # given
    catalog = read_catalog(language)

    # when
    untranslated = sorted(
        str(message)
        for message in extract_messages()
        if not is_translated(catalog, message)
    )

    # then
    assert untranslated == []


@pytest.mark.parametrize("language", TRANSLATED)
def test_translations_keep_every_field(language):
    # given
    catalog = read_catalog(language)

    # when
    broken = sorted(
        str(entry.id)
        for entry in catalog
        if entry.id
        for source, translation in _pair_forms(entry.id, entry.string)
        if find_fields(source) != find_fields(translation)
    )

    # then
    assert broken == []


def _pair_forms(
    message: MessageId, translation: str | tuple[str, ...]
) -> list[tuple[str, str]]:
    """A plural's every form must keep the plural message's fields."""
    if isinstance(message, str):
        return [(message, str(translation))]
    return [(message[1], form) for form in translation]
