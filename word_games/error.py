class WordGamesError(Exception): ...


class InvalidGameContentError(WordGamesError): ...


class InvalidAssignmentFileError(WordGamesError): ...


class SavedGameRemovalError(WordGamesError): ...


class GameEditorError(WordGamesError): ...


class CrosswordEditError(GameEditorError):
    """An edit that would break a crossword rule; the message explains why."""


class FillGapsEditError(GameEditorError):
    """Sentences not ready to save, or a gap that cannot be made there; the
    message explains why."""


class MissingTitleError(GameEditorError): ...


class NotEditableError(GameEditorError):
    """A saved game whose answers this computer does not have."""


class MemoryEditError(GameEditorError):
    """A memory game that is not ready to save; the message explains why."""


class MatchingEditError(GameEditorError):
    """A matching game that is not ready to save; the message explains why."""


class InvalidPictureError(WordGamesError): ...


class InvalidClipError(WordGamesError): ...


class QuizEditError(GameEditorError):
    """A quiz not ready to save; the message explains why."""
