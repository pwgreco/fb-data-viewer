import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fbviewer.api.app import create_app
from fbviewer.config import Library
from fbviewer.fixture import make_fixture
from fbviewer.index.runner import run_index


@pytest.fixture(scope="session")
def fixture_src(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The generated export, never indexed: copy it before writing to it."""
    return make_fixture(tmp_path_factory.mktemp("fixture-src"))


@pytest.fixture
def fresh_dir(fixture_src: Path, tmp_path: Path) -> Path:
    """A private copy of the fixture for tests that change data or the index."""
    dst = tmp_path / "data"
    shutil.copytree(fixture_src, dst)
    return dst


@pytest.fixture(scope="session")
def indexed(fixture_src: Path, tmp_path_factory: pytest.TempPathFactory) -> Library:
    """One shared, fully indexed copy for read-only tests."""
    dst = tmp_path_factory.mktemp("indexed") / "data"
    shutil.copytree(fixture_src, dst)
    lib = Library.open(dst)
    run_index(lib)
    return lib


@pytest.fixture(scope="session")
def client(indexed: Library) -> Iterator[TestClient]:
    with TestClient(create_app(indexed, start_index=False)) as c:
        yield c
