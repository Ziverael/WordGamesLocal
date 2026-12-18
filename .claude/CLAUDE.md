# Word Games Local

Offline desktop application for language teachers: they author assignments, play them locally to test them, and export them to a file. Students import the file and play it in their own client.

General engineering, Python and testing conventions live in `.claude/rules/`. This file holds only the facts of this project.

## Stack

Python, `Kivy`. Must run on Linux, Windows 10/11 and macOS. The program should have an installer.

## Commands

Run in container `wordgames-app-dev-helper`. The `just` recipes are started from the host and enter the container themselves.
- tests: `just test <path>`; filter by marker with `just test ./tests "-m atomic"` (single-word filters only)
- lint + check: `just fc`
- desktop clients: `just run` (teacher) or `just run student` (on the host, needs a display)
- client bundles: `just package` (PyInstaller, output in `dist/`)
- translations: `just translations` (extract marked text, merge it into every `.po` file, compile); `run`, `test` and `package` compile first

## Layout

- source package: `word_games/`
- tests: `tests/unit/`, `tests/component/`

## Architecture

- **Clients:** two applications from one package, `teacher/main.py` and `student/main.py`. The student client never imports teacher-only code, because PyInstaller bundles whatever its entry point imports.
- **Layers:** Kivy UI (`<client>/main.py`, `ui/`) → `<domain>/controller.py` → `<domain>/storage.py`, `<domain>/protection.py`, `<domain>/model.py`. Domains never import Kivy. No business logic in UI code.
- **Trust boundaries:** imported assignment files are untrusted. Check size limits, Pydantic validation and bounded KDF parameters. No plaintext answer may reach an exported file. The one exception is a game whose teacher chose to show the right answer after a wrong one: it carries them scrambled, which is not a protection (see `assignment/protection.py`).
- **Persistence:** assignment files only (`.json`), no database, archives or companion files. Pictures are Base64 text in the assignment's `pictures`. The teacher client also keeps each game's authored content, answers included, in its private data folder, so saved games can be edited (see `assignment/authoring.py`); it is never exported, and the student client must not import that module. `schema_version` counts from the first tagged release (`v*`); until then it stays 1 and the format may change freely. After it, a change to `Assignment` or to a game's public content bumps `schema_version`; older files stay loadable or are rejected with a clear error.
- **Slow operations:** scrypt and file I/O must not run on the Kivy UI thread.
- **Translations:** gettext catalogs in `word_games/locale/`, maintained with Babel. The interface text is English in the source and marked for translation (see `word_games/i18n.py`): `_()`/`ngettext()` in Python, `N_()` for constants translated where shown, `tr._()` in `.kv`. Every new message needs a Polish translation; `tests/unit/i18n/test_catalogs.py` enforces it. What a teacher writes is never translated.

## Testing notes

- Use the `fast_scrypt_params` fixture from `tests/conftest.py` wherever answers are sealed; the default cost is deliberately slow.
- Test file persistence with `tmp_path`.
- `polyfactory` is available for factories in `tests/conftest.py`.
- e2e tests are not set up; adding pytest-bdd or a GUI driver needs approval first.
