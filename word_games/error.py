class WordGamesError(Exception): ...


class InvalidGameContentError(WordGamesError): ...


class InvalidAssignmentFileError(WordGamesError): ...


class SavedGameRemovalError(WordGamesError): ...


class GameEditorError(WordGamesError): ...


class CrosswordEditError(GameEditorError):
    """An edit that would break a crossword rule; the message explains why."""


class MissingTitleError(GameEditorError): ...
