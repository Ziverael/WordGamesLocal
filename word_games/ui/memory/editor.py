"""Memory editor: what a pair is, the pairs, the order of the cards, and
saving.

The rules live in `word_games.game.memory_draft`. The cards are always
shown face up beside the pairs, and can be moved when the teacher lays them
out by hand. Pictures are compressed in the background as they are added
and kept here until the game is saved.
"""

from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Final

from kivy.clock import Clock
from kivy.lang import Builder
from kivy.properties import (
    BooleanProperty,
    ObjectProperty,
    OptionProperty,
    StringProperty,
)
from kivy.uix.boxlayout import BoxLayout

from word_games.assignment.authoring import EditableGame
from word_games.assignment.controller import (
    LARGE_GAME_BYTES,
    require_title,
)
from word_games.error import GameEditorError
from word_games.game.memory import CardOrder, Memory, MemoryVariant
from word_games.game.memory_draft import (
    CardKey,
    MemoryDraft,
    PairKey,
    add_pair,
    arrange_cards,
    build_memory,
    list_pictures,
    read_face,
    remove_pair,
    reopen_memory,
    set_match,
    set_order,
    set_picture,
    set_variant,
    set_word,
    shuffle_layout,
    swap_cards,
)
from word_games.game.model import GameType
from word_games.i18n import gettext as _
from word_games.i18n import gettext_noop as N_
from word_games.picture import (
    Picture,
    PictureName,
    PixelData,
    compress_picture,
    decode_picture,
    measure_pictures,
)
from word_games.ui import widgets  # noqa: F401  registers the kv widgets
from word_games.ui.background import run_in_background
from word_games.ui.card_grid import MAX_CARD_PIXELS, CardLook, build_texture
from word_games.ui.memory.arranger import CardArranger  # noqa: F401  used in kv
from word_games.ui.memory.picture_chooser import PictureChooser, locate_pictures
from word_games.ui.saving import SavesGame
from word_games.ui.widgets import ask_to_confirm, scroll_into_view


if TYPE_CHECKING:
    from kivy.graphics.texture import Texture


_MEGABYTE: Final = 1024 * 1024
# Untranslated; translated where shown.
VARIANT_HELP: Final = {
    MemoryVariant.same_word: N_(
        "Both cards of a pair show the same word. Write each word once."
    ),
    MemoryVariant.two_words: N_(
        "The cards of a pair show two words that belong together: for example"
        " a word and its synonym (big, large) or a verb and its other form"
        " (go, went)."
    ),
    MemoryVariant.word_and_picture: N_(
        "One card of a pair shows a word, the other a PNG or JPG picture of"
        " it. Large pictures are shrunk and compressed."
    ),
}
ORDER_HELP: Final = {
    CardOrder.random: N_(
        "The cards are shuffled once, when you save. Every play has them in"
        " the same places."
    ),
    CardOrder.random_always: N_("The cards are shuffled anew for every play."),
    CardOrder.manual: N_(
        "The cards stay where you put them. Drag a card onto another to swap"
        " them, or click one and then the other."
    ),
}


class PairRow(BoxLayout):
    """One pair: its word and, depending on the variant, its match."""

    key = ObjectProperty()
    number = StringProperty()
    word = StringProperty()
    match = StringProperty()
    texture = ObjectProperty(None, allownone=True)
    variant = OptionProperty(
        MemoryVariant.same_word, options=list(MemoryVariant)
    )

    __events__ = (
        "on_word_edited",
        "on_match_edited",
        "on_pick_picture",
        "on_remove",
        "on_next",
    )

    def on_word_edited(self, word: str) -> None: ...

    def on_match_edited(self, match: str) -> None: ...

    def on_pick_picture(self) -> None: ...

    def on_remove(self) -> None: ...

    def on_next(self) -> None: ...


class MemoryEditor(SavesGame, BoxLayout):
    game_type = GameType.memory

    draft = ObjectProperty(MemoryDraft())
    # The draft's own, for the kv rules: they do not notice a change inside
    # an object that is not a Kivy one.
    variant = OptionProperty(
        MemoryVariant.same_word, options=list(MemoryVariant)
    )
    order = OptionProperty(CardOrder.random, options=list(CardOrder))
    variant_help = StringProperty()
    order_help = StringProperty()
    show_legend = BooleanProperty(defaultvalue=False)

    def __init__(self, **kwargs: object) -> None:
        self._pictures: dict[PictureName, Picture] = {}
        self._textures: dict[PictureName, Texture] = {}
        self._rows: dict[PairKey, PairRow] = {}
        self._folder: Path | None = None
        super().__init__(**kwargs)
        self._show_draft()
        self._mark_saved()

    def open_game(self, saved: EditableGame, game: Memory) -> None:
        self._opened = saved.source
        self._pictures = dict(saved.pictures)
        self._textures = {
            name: build_texture(pixels)
            for name, pixels in saved.previews.items()
        }
        self.draft = reopen_memory(game)
        self.assignment_title = saved.source.title
        self._mark_saved()

    def choose_variant(self, variant: MemoryVariant) -> None:
        self._attempt(lambda: set_variant(self.draft, variant))

    def choose_order(self, order: CardOrder) -> None:
        self._attempt(lambda: set_order(self.draft, order))

    def shuffle(self) -> None:
        self._attempt(lambda: shuffle_layout(self.draft))

    def swap(self, one: int, other: int) -> None:
        self._attempt(lambda: swap_cards(self.draft, one, other))

    def add_pair(self) -> None:
        if self._attempt(lambda: add_pair(self.draft)):
            self._focus_pair(len(self.draft.pairs) - 1)

    def remove_pair(self, key: PairKey) -> None:
        self._attempt(lambda: remove_pair(self.draft, key))

    def go_to_next_pair(self, key: PairKey) -> None:
        """Enter in a pair: to the next one, adding it after the last."""
        place = [pair.key for pair in self.draft.pairs].index(key) + 1
        if place == len(self.draft.pairs):
            self.add_pair()
        else:
            self._focus_pair(place)

    def _focus_pair(self, place: int) -> None:
        """A frame later: a field gives the keyboard up after Enter, and a
        new row has no place to scroll to yet."""
        row = self._rows[self.draft.pairs[place].key]
        Clock.schedule_once(lambda _dt: self._enter_row(row))

    def _enter_row(self, row: PairRow) -> None:
        if row.parent is not None:
            row.ids.word.focus = True
            scroll_into_view(self.ids.scroll, row)

    # Pictures

    def pick_picture(self, key: PairKey) -> None:
        chooser = PictureChooser(folder=str(self._folder or locate_pictures()))
        chooser.bind(
            on_choose=lambda _chooser, path: self.add_picture(key, path)
        )
        chooser.open()

    def add_picture(self, key: PairKey, path: Path) -> None:
        self._folder = path.parent
        self.hint = _("Adding {file}…").format(file=path.name)
        run_in_background(
            partial(_prepare_picture, path),
            on_done=partial(self._keep_picture, key),
            on_error=self._report_failure,
        )

    def _keep_picture(
        self, key: PairKey, prepared: tuple[Picture, PixelData]
    ) -> None:
        picture, pixels = prepared
        self._pictures[picture.name] = picture
        self._textures[picture.name] = build_texture(pixels)
        self._attempt(lambda: set_picture(self.draft, key, picture.name))

    def _report_failure(self, error: Exception) -> None:
        self.hint = str(error)

    # Showing the draft

    def on_draft(self, *_args: object) -> None:
        self._show_draft()

    def _show_draft(self) -> None:
        self.variant = self.draft.variant
        self.order = self.draft.order
        self.variant_help = _(VARIANT_HELP[self.draft.variant])
        self.order_help = _(ORDER_HELP[self.draft.order])
        self._list_pairs()
        self.ids.cards.show_cards(
            [self._read_look(card) for card in arrange_cards(self.draft)]
        )
        for card in self.ids.cards.cards:
            card.face_up = True

    def _list_pairs(self) -> None:
        """Keeps the rows there are, so a word being typed keeps its
        cursor."""
        for key in self._rows.keys() - {pair.key for pair in self.draft.pairs}:
            self.ids.pairs.remove_widget(self._rows.pop(key))
        for number, pair in enumerate(self.draft.pairs, start=1):
            if pair.key not in self._rows:
                self._rows[pair.key] = self._build_row(pair.key)
                self.ids.pairs.add_widget(self._rows[pair.key])
            row = self._rows[pair.key]
            row.number = str(number)
            row.variant = self.draft.variant
            row.word, row.match = pair.word, pair.match
            row.texture = self._textures[pair.picture] if pair.picture else None

    def _build_row(self, key: PairKey) -> PairRow:
        row = PairRow(key=key)
        row.bind(
            on_word_edited=lambda row, word: self._edit(
                lambda: set_word(self.draft, row.key, word)
            ),
            on_match_edited=lambda row, match: self._edit(
                lambda: set_match(self.draft, row.key, match)
            ),
            on_pick_picture=lambda row: self.pick_picture(row.key),
            on_remove=lambda row: self.remove_pair(row.key),
            on_next=lambda row: self.go_to_next_pair(row.key),
        )
        return row

    def _read_look(self, card: CardKey) -> CardLook:
        face = read_face(self.draft, card)
        if face is None:
            return CardLook()
        return CardLook(
            face.text or "",
            self._textures[face.picture] if face.picture else None,
        )

    # Saving

    def save(self) -> None:
        try:
            title = require_title(self.assignment_title)
            game = build_memory(self.draft)
        except GameEditorError as error:
            self.hint = str(error)
            return
        content = game.model_dump(mode="json")
        pictures = [
            self._pictures[name] for name in sorted(list_pictures(self.draft))
        ]
        start = partial(self._start_saving, title, content, pictures)
        size = measure_pictures(pictures)
        if size <= LARGE_GAME_BYTES:
            start()
            return
        ask_to_confirm(
            _(
                "This game takes {size} MB because of its pictures, which"
                " makes it hard to send. Smaller pictures are better. Save it"
                " anyway?"
            ).format(size=round(size / _MEGABYTE)),
            _("Save anyway"),
            start,
        )

    def _edit(self, edit: Callable[[], MemoryDraft]) -> None:
        """For a text field, which also fires when the draft fills it."""
        draft = edit()
        if draft != self.draft:
            self.draft = draft
            self.hint = ""

    def _attempt(self, edit: Callable[[], MemoryDraft]) -> bool:
        try:
            self.draft = edit()
        except GameEditorError as error:
            self.hint = str(error)
            return False
        self.hint = ""
        return True


def _prepare_picture(path: Path) -> tuple[Picture, PixelData]:
    picture = compress_picture(path)
    return picture, decode_picture(picture.data, MAX_CARD_PIXELS)


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
