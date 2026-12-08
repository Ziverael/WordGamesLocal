"""The bar under every game: Submit while playing, then the score gauge,
the verdict, Retake and Close.

`status` is what a game tells while it is played, such as the time.
"""

from pathlib import Path

from kivy.lang import Builder
from kivy.properties import BooleanProperty, StringProperty
from kivy.uix.boxlayout import BoxLayout

from word_games.ui import score_gauge, widgets  # noqa: F401  registers kv rules


class ResultBar(BoxLayout):
    checking = BooleanProperty(defaultvalue=False)
    submitted = BooleanProperty(defaultvalue=False)
    verdict = StringProperty()
    status = StringProperty()

    __events__ = ("on_submit", "on_retake", "on_close")

    def on_submit(self) -> None: ...

    def on_retake(self) -> None: ...

    def on_close(self) -> None: ...

    def show_score(self, score: int, total: int) -> None:
        self.ids.gauge.fill_to(score, total)

    def show_level(self, level: float, text: str, detail: str) -> None:
        self.ids.gauge.pour(level, text, detail)

    def clear_score(self) -> None:
        self.ids.gauge.reset()


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
