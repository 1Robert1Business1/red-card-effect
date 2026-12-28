"""Check that an interrupted download can't leave the project with half its data."""

import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import build_db  # noqa: E402
import download  # noqa: E402

NAME = "england_premier-league-2022-2023.json"


@pytest.fixture
def raw(tmp_path, monkeypatch):
    monkeypatch.setattr(download, "RAW", tmp_path)
    return tmp_path


def serve(monkeypatch, body):
    monkeypatch.setattr(download, "urlopen", lambda url, timeout: io.BytesIO(body))


def test_cut_off_response_is_not_saved(raw, monkeypatch):
    serve(monkeypatch, b'[{"home": "a"')
    with pytest.raises(ValueError):
        download.fetch(NAME)
    assert not (raw / NAME).exists()


def test_stopping_while_saving_does_not_leave_a_file_that_looks_finished(raw, monkeypatch):
    def stop_half_way(path, body):
        with open(path, "wb") as f:
            f.write(body[: len(body) // 2])
        raise KeyboardInterrupt

    serve(monkeypatch, b"[1, 2, 3]")
    with monkeypatch.context() as m:
        m.setattr(Path, "write_bytes", stop_half_way)
        with pytest.raises(KeyboardInterrupt):
            download.fetch(NAME)
    assert NAME in download.missing()

    download.fetch(NAME)
    assert (raw / NAME).read_bytes() == b"[1, 2, 3]"


def test_build_stops_when_a_file_is_missing(raw):
    for name in download.file_names()[1:]:
        (raw / name).write_text("[]")
    with pytest.raises(SystemExit, match="1 match files are missing"):
        build_db.main()
