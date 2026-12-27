"""Exercise the examples' real async and synchronous clients without network I/O."""

from __future__ import annotations

import logging
import runpy
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from py_gdelt.exceptions import APIError
from py_gdelt.sources.files import FileSource


EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def use_sample(monkeypatch: pytest.MonkeyPatch, data: bytes) -> None:
    """Keep actual file streaming, parsing, filtering and session management."""

    async def download(source: FileSource, url: str) -> bytes:
        assert not source.client.is_closed
        return data

    monkeypatch.setattr(FileSource, "get_files_for_date_range", AsyncMock(return_value=["sample"]))
    monkeypatch.setattr(FileSource, "download_and_extract", download)


def test_gkg_script(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    row = [""] * 27
    row[:5] = ["20260101000000-1", "20260101000000", "1", "news.test", "https://news.test/"]
    row[8] = "ENV_CLIMATECHANGE,1;ECON_STOCKMARKET,2"
    row[10] = "1#United States#US#US#38#-97#US"
    row[14] = "United Nations,5"
    row[15] = "1,2,1,3,4,5,100"
    row[22] = "10|5|said|Hello"
    row[26] = "<PAGE_TITLE>News</PAGE_TITLE>"
    use_sample(monkeypatch, "\t".join(row).encode())

    runpy.run_path(str(EXAMPLES / "gkg_example.py"), run_name="__main__")

    output = capsys.readouterr().out
    assert "Fetched 1 GKG records" in output
    assert "Quote: Hello" in output
    assert "ECON_STOCKMARKET (offset: 2)" in output
    assert "Streamed 1 records synchronously" in output


@pytest.mark.parametrize("with_election", [True, False], ids=["all-matches", "no-election"])
def test_ngrams_script(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, *, with_election: bool
) -> None:
    """Run all four queries, even when the distribution has no matching records."""
    data = (
        b'{"date":"20260101000000","ngram":"climate","lang":"en","type":1,"pos":0}\n'
        b'{"date":"20260101000000","ngram":"peace","lang":"fr","type":1,"pos":50}\n'
        b'{"date":"20260101000000","ngram":"technology","lang":"en","type":1,"pos":10}\n'
    )
    if with_election:
        data += b'{"date":"20260101000000","ngram":"election","lang":"en","type":1,"pos":80}'
    use_sample(monkeypatch, data)
    with caplog.at_level(logging.INFO):
        runpy.run_path(str(EXAMPLES / "ngrams_example.py"), run_name="__main__")

    assert "Found 1 climate mentions" in caplog.text
    assert "fr: 1 mentions" in caplog.text
    if with_election:
        assert "Late (70-90): 1 (100.0%)" in caplog.text
    else:
        assert "Position distribution across 0 records" in caplog.text
    assert "Found 1 technology mentions" in caplog.text
    assert not any(record.levelno >= logging.ERROR for record in caplog.records)


@pytest.mark.parametrize("script", ["gkg_example.py", "ngrams_example.py"])
def test_failed_query_fails_script(monkeypatch: pytest.MonkeyPatch, script: str) -> None:
    monkeypatch.setattr(
        FileSource, "get_files_for_date_range", AsyncMock(side_effect=APIError("lookup failed"))
    )
    with pytest.raises(APIError, match="lookup failed"):
        runpy.run_path(str(EXAMPLES / script), run_name="__main__")
