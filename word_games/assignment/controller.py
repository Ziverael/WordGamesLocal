"""Assignment use cases.

Teachers test an assignment through the same sealed path students use,
so "run locally" exercises exactly what will be exported.
"""

import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final, NamedTuple

from word_games.assignment.model import (
    SCHEMA_VERSION,
    Assignment,
    Effort,
    Grading,
    PlayStatus,
    Progress,
    SavedGame,
    SavedGames,
    SavedGameWithChecksum,
    Score,
    StudentAnswers,
)
from word_games.assignment.protection import (
    is_answer_correct,
    scramble_answer,
    seal_answer_key,
    unscramble_answer,
)
from word_games.assignment.storage import (
    delete_assignment_file,
    get_file_checksum,
    list_assignment_files,
    load_assignment,
    read_file_date,
    save_assignment,
)
from word_games.clip import (
    ClipName,
    encode_clip,
    restore_clip,
    store_clip,
)
from word_games.constants import MEGABYTE
from word_games.error import InvalidAssignmentFileError, MissingTitleError
from word_games.game.factory import create_game, find_subtype
from word_games.game.model import GameType, ItemId
from word_games.game.quiz_play import Mark
from word_games.i18n import gettext as _
from word_games.media import NO_MEDIA, Media
from word_games.picture import (
    PictureName,
    PixelData,
    encode_picture,
    unpack_picture,
)


# Above this a teacher is advised to use smaller pictures.
LARGE_GAME_BYTES: Final = 100 * MEGABYTE


def create_assignment(
    title: str,
    game_type: GameType,
    authored_content: object,
    media: Media = NO_MEDIA,
) -> Assignment:
    game = create_game(game_type, authored_content)
    split = game.split_answers()
    sealed = seal_answer_key(split.answer_key, rules=split.rules)
    return Assignment(
        title=title,
        game_type=game_type,
        content=split.public,
        answer_key=sealed,
        scrambled_answers={
            item_id: scramble_answer(sealed, item_id, answer)
            for item_id, answer in split.answer_key.items()
        }
        if split.reveals_answers
        else {},
        pictures={
            picture.name: encode_picture(picture) for picture in media.pictures
        },
        sounds={clip.name: encode_clip(clip) for clip in media.sounds},
        created_at=datetime.now(tz=UTC),
    )


def find_correct_items(
    assignment: Assignment, answers: StudentAnswers
) -> frozenset[ItemId]:
    return frozenset(
        item_id
        for item_id in assignment.answer_key.digests
        if is_answer_correct(
            assignment.answer_key, item_id, answers.get(item_id, "")
        )
    )


def grade_attempt(assignment: Assignment, answers: StudentAnswers) -> Grading:
    """Compares the answers with the sealed key; changes nothing. A
    teacher's test play is graded this way, leaving the file as exported."""
    correct = find_correct_items(assignment, answers)
    score = Score(correct=len(correct), total=assignment.total)
    return Grading(
        correct=correct,
        score=score,
        assignment=assignment,
        revealed=reveal_answers(assignment, answers, correct),
    )


def reveal_answers(
    assignment: Assignment,
    answers: StudentAnswers,
    correct: frozenset[ItemId],
) -> dict[ItemId, str]:
    """Only for a wrong answer, in a game that allows it. An item left empty
    reveals nothing: submitting at once would show every answer."""
    revealed = {
        item_id: unscramble_answer(assignment.answer_key, item_id, scrambled)
        for item_id, scrambled in assignment.scrambled_answers.items()
        if item_id not in correct and answers.get(item_id, "").strip()
    }
    return {
        item_id: answer
        for item_id, answer in revealed.items()
        if answer is not None
    }


def grade_and_record_attempt(
    assignment: Assignment,
    answers: StudentAnswers,
    path: Path,
    effort: Effort | None = None,
) -> Grading:
    """A student's play: graded, and a better score kept in the game file."""
    grading = grade_attempt(assignment, answers)
    recorded = record_best_score(
        assignment, Progress(best=grading.score.correct, effort=effort), path
    )
    return grading._replace(assignment=recorded)


def record_best_score(
    assignment: Assignment, attempt: Progress, path: Path
) -> Assignment:
    if not improves_best(assignment.progress, attempt):
        return assignment
    updated = assignment.model_copy(
        update={"schema_version": SCHEMA_VERSION, "progress": attempt}
    )
    save_assignment(updated, path)
    return updated


def improves_best(progress: Progress | None, attempt: Progress) -> bool:
    """The first finished attempt always counts, even with no word right:
    it marks the game as played. Between equal scores less time wins, then
    fewer tries, in a game that measures them."""
    if progress is None or progress.best < attempt.best:
        return True
    if progress.best > attempt.best or None in (
        progress.effort,
        attempt.effort,
    ):
        return False
    return _rank_effort(attempt.effort) < _rank_effort(progress.effort)


def _rank_effort(effort: Effort | None) -> tuple[int, int]:
    return (0, 0) if effort is None else (effort.seconds, effort.tries)


def find_record(assignment: Assignment) -> int | None:
    """The best time, in seconds, of a game played to its full score. Less
    than that has no time to beat: giving up at once would be fastest."""
    progress = assignment.progress
    if (
        progress is None
        or progress.effort is None
        or progress.best < assignment.total
    ):
        return None
    return progress.effort.seconds


def check_pair(assignment: Assignment, first: ItemId, second: ItemId) -> bool:
    """Whether two memory cards belong together. The key is sealed under
    one card of each pair, and nothing tells which."""
    return is_answer_correct(
        assignment.answer_key, first, second
    ) or is_answer_correct(assignment.answer_key, second, first)


def check_placement(
    assignment: Assignment, card: ItemId, target: ItemId
) -> bool:
    """Whether a matching game's card belongs where it was placed."""
    return is_answer_correct(assignment.answer_key, card, target)


def check_choice(
    assignment: Assignment,
    item_id: ItemId,
    options: Sequence[str],
    chosen: int,
) -> Mark:
    """Right or wrong, and which option is right. With so few options each
    can be tried against the sealed key, which a student could do too: a
    quiz's answers are never safer than that (see
    `word_games.assignment.protection`)."""
    key = assignment.answer_key
    if is_answer_correct(key, item_id, options[chosen]):
        return Mark(correct=True, right=chosen)
    right = next(
        (
            place
            for place, option in enumerate(options)
            if place != chosen and is_answer_correct(key, item_id, option)
        ),
        chosen,
    )
    return Mark(correct=False, right=right)


def grade_quiz(
    assignment: Assignment,
    answers: StudentAnswers,
    options: Mapping[ItemId, Sequence[str]],
) -> Grading:
    """Graded, and every wrong or missing answer revealed."""
    grading = grade_attempt(assignment, answers)
    revealed = {
        item_id: choices[
            check_choice(
                assignment,
                item_id,
                choices,
                _place_of(choices, answers.get(item_id, "")),
            ).right
        ]
        for item_id, choices in options.items()
        if item_id not in grading.correct
    }
    return grading._replace(revealed=revealed)


def grade_and_record_quiz(
    assignment: Assignment,
    answers: StudentAnswers,
    options: Mapping[ItemId, Sequence[str]],
    path: Path,
) -> Grading:
    grading = grade_quiz(assignment, answers, options)
    recorded = record_best_score(
        assignment, Progress(best=grading.score.correct), path
    )
    return grading._replace(assignment=recorded)


def _place_of(choices: Sequence[str], answer: str) -> int:
    return choices.index(answer) if answer in choices else 0


class UnpackedMedia(NamedTuple):
    pictures: dict[PictureName, PixelData]
    sounds: dict[ClipName, Path]


def unpack_media(
    assignment: Assignment,
    pictures: Iterable[PictureName],
    sounds: Iterable[ClipName],
    max_side: int,
    folder: Path,
) -> UnpackedMedia:
    return UnpackedMedia(
        unpack_pictures(assignment, pictures, max_side),
        unpack_clips(assignment, sounds, folder),
    )


def unpack_clips(
    assignment: Assignment, names: Iterable[ClipName], folder: Path
) -> dict[ClipName, Path]:
    """Checked and written as files, which is what the sound player plays."""
    return {
        name: store_clip(
            restore_clip(name, assignment.sounds.get(name, "")), folder
        )
        for name in names
    }


def unpack_pictures(
    assignment: Assignment, names: Iterable[PictureName], max_side: int
) -> dict[PictureName, PixelData]:
    """The pictures a game shows, ready to draw."""
    return {
        name: unpack_picture(assignment.pictures.get(name, ""), max_side)
        for name in names
    }


def require_title(title: str) -> str:
    if not (stripped := title.strip()):
        msg = _("Add a title before saving.")
        raise MissingTitleError(msg)
    return stripped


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
        saved_at=assignment.created_at or read_file_date(path),
        best=None if progress is None else progress.best,
        total=assignment.total,
        status=find_play_status(assignment),
        effort=None if progress is None else progress.effort,
    )


def find_play_status(assignment: Assignment) -> PlayStatus:
    if assignment.progress is None:
        return PlayStatus.not_played
    if assignment.progress.best == assignment.total:
        return PlayStatus.perfect
    return PlayStatus.completed


def filter_by_title(games: Iterable[SavedGame], phrase: str) -> list[SavedGame]:
    """Games with the phrase anywhere in the title, upper or lower case."""
    wanted = _fold_text(phrase.strip())
    return [game for game in games if wanted in _fold_text(game.title)]


def _fold_text(text: str) -> str:
    """An accented letter can be written as one character or as two."""
    return unicodedata.normalize("NFC", text).casefold()


def sort_saved_games(games: list[SavedGame]) -> list[SavedGame]:
    return sorted(games, key=lambda game: game.title.casefold())


def remove_saved_game(path: Path, folder: Path) -> None:
    delete_assignment_file(path, folder)
