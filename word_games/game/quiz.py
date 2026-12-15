"""Quiz: questions with 2 to 6 options, one of them right.

A question shows text, a picture, both, a sound, or a sound and text; never
a picture and a sound together. Options are text, labelled A, B, C… by the
program, never by the teacher.

Each question is one answer-key item, sealed under the text of its right
option. A quiz may show whether an answer is right right after it is
chosen, let the player go back to earlier questions, and limit the time
per question or for the whole quiz.
"""

from enum import StrEnum, auto
from typing import Annotated, Final, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    NonNegativeInt,
    StringConstraints,
    model_validator,
)

from word_games.clip import ClipName
from word_games.game.model import (
    GameEntry,
    SplitContent,
    raise_if_duplicated_item_ids,
)
from word_games.picture import PictureName


MIN_QUESTIONS: Final = 1
MAX_QUESTIONS: Final = 30
MIN_OPTIONS: Final = 2
MAX_OPTIONS: Final = 6
OPTION_LETTERS: Final = "ABCDEF"
MAX_QUESTION_LENGTH: Final = 500
MAX_OPTION_LENGTH: Final = 200
MIN_TIME_LIMIT: Final = 5
MAX_TIME_LIMIT: Final = 2 * 60 * 60

type OptionText = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=MAX_OPTION_LENGTH
    ),
]
type QuestionText = Annotated[str, Field(max_length=MAX_QUESTION_LENGTH)]


class RevealMode(StrEnum):
    after_each = auto()
    at_end = auto()


class TimerMode(StrEnum):
    off = auto()
    per_question = auto()
    per_quiz = auto()


class QuizTimer(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    mode: TimerMode = TimerMode.off
    seconds: Annotated[int, Field(ge=MIN_TIME_LIMIT, le=MAX_TIME_LIMIT)] = 30


class QuizSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    reveal: RevealMode = RevealMode.at_end
    allows_going_back: bool = True
    timer: QuizTimer = QuizTimer()


class QuestionContent(GameEntry):
    """What the player sees of a question."""

    text: QuestionText = ""
    picture: PictureName | None = None
    sound: ClipName | None = None
    options: list[OptionText] = Field(
        min_length=MIN_OPTIONS, max_length=MAX_OPTIONS
    )

    @model_validator(mode="after")
    def _shows_something(self) -> Self:
        if not (self.text.strip() or self.picture or self.sound):
            msg = "A question shows a text, a picture or a sound."
            raise ValueError(msg)
        if self.picture and self.sound:
            msg = "A question cannot show a picture and a sound together."
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _options_differ(self) -> Self:
        folded = {option.casefold() for option in self.options}
        if len(folded) != len(self.options):
            msg = "Two options of a question are the same."
            raise ValueError(msg)
        return self


class QuizQuestion(QuestionContent):
    correct_option: NonNegativeInt

    @model_validator(mode="after")
    def _correct_option_exists(self) -> Self:
        if self.correct_option >= len(self.options):
            msg = "Correct option index is out of range."
            raise ValueError(msg)
        return self


class Quiz(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    questions: list[QuizQuestion] = Field(
        min_length=MIN_QUESTIONS, max_length=MAX_QUESTIONS
    )
    settings: QuizSettings = QuizSettings()

    @model_validator(mode="after")
    def _item_ids_are_unique(self) -> Self:
        raise_if_duplicated_item_ids(q.item_id for q in self.questions)
        return self

    def split_answers(self) -> SplitContent:
        public_questions: list[JsonValue] = [
            question.model_dump(
                mode="json", exclude={"correct_option"}, exclude_none=True
            )
            for question in self.questions
        ]
        answer_key = {
            question.item_id: question.options[question.correct_option]
            for question in self.questions
        }
        return SplitContent(
            public={
                "questions": public_questions,
                "settings": self.settings.model_dump(mode="json"),
            },
            answer_key=answer_key,
        )
