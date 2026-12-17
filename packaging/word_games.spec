# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build of both clients.

Run from the repository root:

    pyinstaller --noconfirm packaging/word_games.spec

Each client gets its own Analysis, so a bundle holds only what its entry
point imports and only the UI files (.kv, icons) listed for it. The student bundle
therefore carries no authoring screens.
"""

import os
import sys
from pathlib import Path
from typing import NamedTuple


# No window while building. On Windows PyInstaller imports every collected
# package to see which DLL folders it adds, `kivy.core.window` among them,
# and importing it opens a window. A build machine without a graphics card
# has only OpenGL 1.1, so Kivy stops with an error box that waits for a
# click that never comes, until the CI job is cancelled. Set before Kivy is
# imported, and inherited by PyInstaller's helper processes; the clients
# themselves still choose their window when they start.
os.environ["KIVY_WINDOW"] = ""

from kivy.tools.packaging.pyinstaller_hooks import (  # noqa: E402
    get_deps_minimal,
    hookspath,
    runtime_hooks,
)


PROJECT_ROOT = Path(SPECPATH).parent
UI_DIR = "word_games/ui"
LOCALE_DIR = "word_games/locale"

# A core module left to its default is imported to find its provider, and
# importing the window module opens a window: on a build machine without a
# display (the Linux CI runner) that fails, after falling back to the x11
# provider instead of sdl2. Naming the window provider skips the import.
# The same holds for audio, which plays the full-score fanfare. The clients
# use no video, camera or spell checking, so those are left out.
KIVY_DEPENDENCIES = get_deps_minimal(
    window="sdl2", audio="sdl2", video=None, camera=None, spelling=None
)


class Client(NamedTuple):
    name: str
    entry_point: str
    ui_files: tuple[str, ...]


CLIENTS = (
    Client(
        name="word-games-teacher",
        entry_point="word_games/teacher/main.py",
        ui_files=(
            "widgets.kv",
            "tooltip.kv",
            "screens/teacher_home.kv",
            "screens/game_picker.kv",
            "screens/editor.kv",
            "crossword/editor.kv",
            "matching/editor.kv",
            "memory/editor.kv",
            "fill_gaps/editor.kv",
            "file_chooser.kv",
            "quiz/editor.kv",
            "game_settings.kv",
            "screens/settings.kv",
            "screens/saved_games.kv",
            "screens/player.kv",
            "score_gauge.kv",
            "result_bar.kv",
            "card_grid.kv",
            "crossword_play/player.kv",
            "matching_play/board.kv",
            "matching_play/player.kv",
            "memory_play/player.kv",
            "fill_gaps_play/player.kv",
            "quiz_play/player.kv",
            "question_strip.kv",
            "assets/sounds/*.wav",
            "assets/icons/*/*.png",
            "assets/cursors/*/*.png",
        ),
    ),
    Client(
        name="word-games-student",
        entry_point="word_games/student/main.py",
        ui_files=(
            "widgets.kv",
            "tooltip.kv",
            "screens/student_home.kv",
            "screens/settings.kv",
            "screens/saved_games.kv",
            "screens/player.kv",
            "score_gauge.kv",
            "result_bar.kv",
            "card_grid.kv",
            "crossword_play/player.kv",
            "matching_play/board.kv",
            "matching_play/player.kv",
            "memory_play/player.kv",
            "fill_gaps_play/player.kv",
            "quiz_play/player.kv",
            "question_strip.kv",
            "assets/sounds/*.wav",
            "assets/icons/*/*.png",
            "assets/cursors/*/*.png",
        ),
    ),
)


def windows_dependency_trees() -> list:
    """SDL2, GLEW and ANGLE DLLs are not Python imports, so Analysis misses them."""
    if sys.platform != "win32":
        return []
    from kivy_deps import angle, glew, sdl2

    return [
        Tree(path)
        for path in (*sdl2.dep_bins, *glew.dep_bins, *angle.dep_bins)
    ]


def collect_ui_files(client: Client) -> list[tuple[str, str]]:
    """Each entry of `ui_files` is a glob relative to the UI directory."""
    ui_dir = PROJECT_ROOT / UI_DIR
    return [
        (str(file), str(file.parent.relative_to(PROJECT_ROOT)))
        for pattern in client.ui_files
        for file in sorted(ui_dir.glob(pattern))
    ]


def collect_translations() -> list[tuple[str, str]]:
    """The compiled catalogs, which both clients read (see
    `word_games/i18n.py`). `just package` compiles them first; a missing
    one would leave that language in English, so it stops the build."""
    locale_dir = PROJECT_ROOT / LOCALE_DIR
    catalogs = sorted(locale_dir.glob("*/LC_MESSAGES/*.mo"))
    sources = sorted(locale_dir.glob("*/LC_MESSAGES/*.po"))
    if len(catalogs) != len(sources):
        msg = "Translations are not compiled: run `just translations`."
        raise SystemExit(msg)
    return [
        (str(file), str(file.parent.relative_to(PROJECT_ROOT)))
        for file in catalogs
    ]


def build_client(client: Client) -> None:
    analysis = Analysis(
        [str(PROJECT_ROOT / client.entry_point)],
        pathex=[str(PROJECT_ROOT)],
        datas=collect_ui_files(client) + collect_translations(),
        hookspath=hookspath(),
        runtime_hooks=runtime_hooks(),
        **KIVY_DEPENDENCIES,
    )
    executable = EXE(
        PYZ(analysis.pure),
        analysis.scripts,
        exclude_binaries=True,
        name=client.name,
        console=False,
    )
    bundle = COLLECT(
        executable,
        analysis.binaries,
        analysis.datas,
        *windows_dependency_trees(),
        name=client.name,
    )
    if sys.platform == "darwin":
        BUNDLE(
            bundle,
            name=f"{client.name}.app",
            bundle_identifier=f"local.wordgames.{client.name}",
        )


for client in CLIENTS:
    build_client(client)
