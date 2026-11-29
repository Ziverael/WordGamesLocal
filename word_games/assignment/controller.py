"""Assignment use cases.

Teachers test an assignment through the same sealed path students use,
so "run locally" exercises exactly what will be exported.
"""

from datetime import UTC, datetime
from pathlib import Path

from word_games.assignment.model import (
    Assignment,
    PlayStatus,
    SavedGame,
    SavedGames,
    SavedGameWithChecksum,
    Score,
    StudentAnswers,
)
from word_games.assignment.protection import is_answer_correct, seal_answer_key
from word_games.assignment.storage import (
    delete_assignment_file,
    get_file_checksum,
    list_assignment_files,
    load_assignment,
    read_file_date,
    save_assignment,
)
from word_games.error import InvalidAssignmentFileError, MissingTitleError
from word_games.game.factory import create_game, find_subtype
from word_games.game.model import GameType


def create_assignment(
    title: str, game_type: GameType, authored_content: object
) -> Assignment:
    game = create_game(game_type, authored_content)
    public, answer_key = game.split_answers()
    return Assignment(
        title=title,
        game_type=game_type,
        content=public,
        answer_key=seal_answer_key(answer_key),
        created_at=datetime.now(tz=UTC),
    )


def check_answers(assignment: Assignment, answers: StudentAnswers) -> Score:
    correct = sum(
        is_answer_correct(
            assignment.answer_key, item_id, answers.get(item_id, "")
        )
        for item_id in assignment.answer_key.digests
    )
    return Score(correct=correct, total=len(assignment.answer_key.digests))


def require_title(title: str) -> str:
    if not (stripped := title.strip()):
        msg = "Add a title before saving."
        raise MissingTitleError(msg)
    return stripped


def export_assignment(
    title: str, game_type: GameType, authored_content: object, path: Path
) -> Path:
    assignment = create_assignment(
        require_title(title), game_type, authored_content
    )
    save_assignment(assignment, path)
    return path


def list_saved_games(
    folder: Path, cache: dict[Path, SavedGameWithChecksum]
) -> SavedGames:
    games: list[SavedGame] = []
    unreadable: list[Path] = []
    found_assignments = list_assignment_files(folder)
    for path in found_assignments:
        try:
            checksum = get_file_checksum(path)
            if path in cache and cache[path].checksum == checksum:
                games.append(cache[path].game)
            else:
                game = summarize_saved_game(path, load_assignment(path))
                cache[path] = SavedGameWithChecksum(
                    game=game, checksum=checksum
                )
                games.append(game)
        except (InvalidAssignmentFileError, OSError, ValueError):
            unreadable.append(path)
    for removed_path in cache.keys() - set(found_assignments):
        del cache[removed_path]
    return SavedGames(sort_saved_games(games), unreadable)


def summarize_saved_game(path: Path, assignment: Assignment) -> SavedGame:
    progress = assignment.progress
    return SavedGame(
        path=path,
        title=assignment.title,
        game_type=assignment.game_type,
        subtype=find_subtype(assignment.game_type, assignment.content),
        saved_at=read_file_date(path),
        best=None if progress is None else progress.best,
        total=assignment.total,
        status=find_play_status(assignment),
    )


def find_play_status(assignment: Assignment) -> PlayStatus:
    if assignment.progress is None:
        return PlayStatus.not_played
    if assignment.progress.best == assignment.total:
        return PlayStatus.perfect
    return PlayStatus.completed


def sort_saved_games(games: list[SavedGame]) -> list[SavedGame]:
    return sorted(games, key=lambda game: game.title.casefold())


def remove_saved_game(path: Path, folder: Path) -> None:
    delete_assignment_file(path, folder)
