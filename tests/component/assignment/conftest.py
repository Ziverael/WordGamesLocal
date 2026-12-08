from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from word_games.assignment import authoring


@pytest.fixture(autouse=True)
def authored_folder(
    tmp_path_factory: pytest.TempPathFactory, mocker: MockerFixture
) -> Path:
    """Never the real one of the computer running the tests."""
    folder = tmp_path_factory.mktemp("authored")
    mocker.patch.object(
        authoring, "locate_authored_folder", return_value=folder
    )
    return folder
