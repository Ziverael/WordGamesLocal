"""The settings of a game in the editors: a card of columns, one column per
group of settings.

A setting with several values is a `ChoiceGroup` of segments, one of them
filled; a setting that is on or off is a `SettingSwitch`. The two look
different on purpose, so that a teacher can tell at a glance whether a
button picks one of several values or turns something on.
The columns wrap onto another row when the window is too narrow for them.
"""

from pathlib import Path

from kivy.lang import Builder
from kivy.properties import BooleanProperty, StringProperty
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.stacklayout import StackLayout

from word_games.ui import widgets  # noqa: F401  registers the kv widgets
from word_games.ui.hover import HoverBehavior


class GameSettings(StackLayout): ...


class SettingsColumn(BoxLayout):
    title = StringProperty()


class ChoiceGroup(BoxLayout): ...


class ChoiceSegment(HoverBehavior, ButtonBehavior, Label):
    selected = BooleanProperty(defaultvalue=False)


class SettingSwitch(HoverBehavior, ButtonBehavior, BoxLayout):
    text = StringProperty()
    active = BooleanProperty(defaultvalue=False)


Builder.load_file(str(Path(__file__).with_suffix(".kv")))
