"""Teacher client entry point.

The sound device is opened first, before anything imports a Kivy widget:
Kivy creates the window on such imports, and opening the device after that
can freeze the whole application (see `word_games.ui.sound`). Only then is
the client itself, `word_games.teacher.app`, imported and started.
"""

from word_games.ui.sound import prepare_sound


def run() -> None:
    prepare_sound()
    from word_games.teacher.app import start  # noqa: PLC0415  after the sound

    start()


if __name__ == "__main__":
    run()
