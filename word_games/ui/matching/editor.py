"""Matching editor: pairs, or categories with their cards.

The rules live in `word_games.game.matching_draft`. Both kinds of rows show
one group of the draft: a pair on one line, a category as a name with its
cards under it.
"""

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import (
    BooleanProperty,
    NumericProperty,
    ObjectProperty,
    StringProperty,
)
from kivy.uix.boxlayout import BoxLayout

from word_games.assignment.controller import require_title
from word_games.error import GameEditorError
from word_games.game.matching import CheckMode, Matching, MatchingLayout
from word_games.game.matching_draft import (
    CardKey,
    DraftGroup,
    GroupKey,
    MatchingDraft,
    add_card,
    add_group,
    build_matching,
    find_group,
    has_pile,
    remove_card,
    remove_group,
    reopen_matching,
    set_card,
    set_checking,
    set_target,
    start_draft,
)
from word_games.game.model import GameType
from word_games.ui import (  # noqa: F401  registers the kv widgets
    game_settings,
    widgets,
)
from word_games.ui.saving import SavesGame
from word_games.ui.widgets import TextField, scroll_into_view


if TYPE_CHECKING:
    from word_games.assignment.authoring import EditableGame


class GroupRow(BoxLayout):
    """`on_next` carries the card left with Enter, or None for the target."""

    key = ObjectProperty()
    number = StringProperty()
    target = StringProperty()

    __events__ = (
        "on_target_edited",
        "on_card_edited",
        "on_card_added",
        "on_card_removed",
        "on_remove",
        "on_next",
    )

    def on_target_edited(self, text: str) -> None: ...

    def on_card_edited(self, card: CardKey, text: str) -> None: ...

    def on_card_added(self) -> None: ...

    def on_card_removed(self, card: CardKey) -> None: ...

    def on_remove(self) -> None: ...

    def on_next(self, card: CardKey | None) -> None: ...

    def show_group(self, number: int, group: DraftGroup) -> None:
        self.number = str(number)
        self.target = group.target
        self._show_cards(group)

    def find_field(self, card: CardKey | None) -> TextField:
        return self.ids.target if card is None else self._find_card_field(card)

    def _show_cards(self, group: DraftGroup) -> None:
        raise NotImplementedError

    def _find_card_field(self, card: CardKey) -> TextField:
        raise NotImplementedError


class MatchingPairRow(GroupRow):
    card_key = NumericProperty(0)
    card = StringProperty()

    def _show_cards(self, group: DraftGroup) -> None:
        self.card_key, self.card = group.cards[0]

    def _find_card_field(self, _card: CardKey) -> TextField:
        return self.ids.card


class CategoryCard(BoxLayout):
    key = NumericProperty()
    text = StringProperty()

    __events__ = ("on_text_edited", "on_remove", "on_next")

    def on_text_edited(self, text: str) -> None: ...

    def on_remove(self) -> None: ...

    def on_next(self) -> None: ...


class CategoryRow(GroupRow):
    def __init__(self, **kwargs: object) -> None:
        self._cards: dict[CardKey, CategoryCard] = {}
        super().__init__(**kwargs)

    def _show_cards(self, group: DraftGroup) -> None:
        """Keeps the fields there are, so the one being typed in keeps its
        cursor."""
        present = {card.key for card in group.cards}
        for key in self._cards.keys() - present:
            self.ids.cards.remove_widget(self._cards.pop(key))
        for card in group.cards:
            if card.key not in self._cards:
                self._cards[card.key] = self._build_card(card.key)
                self.ids.cards.add_widget(self._cards[card.key])
            self._cards[card.key].text = card.text

    def _find_card_field(self, card: CardKey) -> TextField:
        return self._cards[card].ids.field

    def _build_card(self, key: CardKey) -> CategoryCard:
        card = CategoryCard(key=key)
        card.bind(
            on_text_edited=lambda card, text: self.dispatch(
                "on_card_edited", card.key, text
            ),
            on_remove=lambda card: self.dispatch("on_card_removed", card.key),
            on_next=lambda card: self.dispatch("on_next", card.key),
        )
        return card


class MatchingEditor(SavesGame, BoxLayout):
    game_type = GameType.matching

    layout = ObjectProperty(MatchingLayout.side_by_side)
    description = StringProperty()
    draft = ObjectProperty(MatchingDraft(MatchingLayout.side_by_side))
    checking = ObjectProperty(CheckMode.at_end)
    has_pile = BooleanProperty(defaultvalue=False)
    show_legend = BooleanProperty(defaultvalue=False)

    def __init__(self, **kwargs: object) -> None:
        self._rows: dict[GroupKey, GroupRow] = {}
        super().__init__(**kwargs)
        self.has_pile = has_pile(self.layout)
        self.draft = start_draft(self.layout)
        self._mark_saved()

    def open_game(self, saved: "EditableGame", game: Matching) -> None:
        self._opened = saved.source
        self.draft = reopen_matching(game)
        self.assignment_title = saved.source.title
        self._mark_saved()

    def choose_checking(self, checking: CheckMode) -> None:
        self.draft = set_checking(self.draft, checking)

    def add_group(self) -> None:
        if self._attempt(lambda: add_group(self.draft)):
            self._focus_field(self.draft.groups[-1].key, None)

    def add_card(self, key: GroupKey) -> None:
        if self._attempt(lambda: add_card(self.draft, key)):
            self._focus_field(key, find_group(self.draft, key).cards[-1].key)

    def go_to_next_field(self, key: GroupKey, card: CardKey | None) -> None:
        """Enter: from the target to its cards. After the last card comes
        a new one in a category, and the next pair among pairs."""
        cards = [item.key for item in find_group(self.draft, key).cards]
        place = -1 if card is None else cards.index(card)
        if place + 1 < len(cards):
            self._focus_field(key, cards[place + 1])
        elif self.layout is MatchingLayout.categories:
            self.add_card(key)
        else:
            self._go_to_next_group(key)

    def _go_to_next_group(self, key: GroupKey) -> None:
        keys = [group.key for group in self.draft.groups]
        place = keys.index(key) + 1
        if place == len(keys):
            self.add_group()
        else:
            self._focus_field(keys[place], None)

    def save(self) -> None:
        try:
            title = require_title(self.assignment_title)
            game = build_matching(self.draft)
        except GameEditorError as error:
            self.hint = str(error)
            return
        self._start_saving(title, game.model_dump(mode="json"))

    def on_draft(self, *_args: object) -> None:
        self.checking = self.draft.checking
        present = {group.key for group in self.draft.groups}
        for key in self._rows.keys() - present:
            self.ids.groups.remove_widget(self._rows.pop(key))
        for number, group in enumerate(self.draft.groups, start=1):
            if group.key not in self._rows:
                self._rows[group.key] = self._build_row(group.key)
                self.ids.groups.add_widget(self._rows[group.key])
            self._rows[group.key].show_group(number, group)

    def _build_row(self, key: GroupKey) -> GroupRow:
        row = (
            CategoryRow(key=key)
            if self.layout is MatchingLayout.categories
            else MatchingPairRow(key=key)
        )
        row.bind(
            on_target_edited=lambda row, text: self._edit(
                lambda: set_target(self.draft, row.key, text)
            ),
            on_card_edited=lambda row, card, text: self._edit(
                lambda: set_card(self.draft, row.key, card, text)
            ),
            on_card_added=lambda row: self.add_card(row.key),
            on_card_removed=lambda row, card: self._attempt(
                lambda: remove_card(self.draft, row.key, card)
            ),
            on_remove=lambda row: self._attempt(
                lambda: remove_group(self.draft, row.key)
            ),
            on_next=lambda row, card: self.go_to_next_field(row.key, card),
        )
        return row

    def _edit(self, edit: Callable[[], MatchingDraft]) -> None:
        """For a text field, which also fires when the draft fills it."""
        draft = edit()
        if draft != self.draft:
            self.draft = draft
            self.hint = ""

    def _attempt(self, edit: Callable[[], MatchingDraft]) -> bool:
        try:
            self.draft = edit()
        except GameEditorError as error:
            self.hint = str(error)
            return False
        self.hint = ""
        return True

    def _focus_field(self, key: GroupKey, card: CardKey | None) -> None:
        """A frame later: a field gives the keyboard up after Enter, and a
        new row has no place to scroll to yet."""
        Clock.schedule_once(lambda _dt: self._enter_field(key, card))

    def _enter_field(self, key: GroupKey, card: CardKey | None) -> None:
        if key in self._rows:
            field = self._rows[key].find_field(card)
            field.focus = True
            scroll_into_view(self.ids.scroll, field)


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
