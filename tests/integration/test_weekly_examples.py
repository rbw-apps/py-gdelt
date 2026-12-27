"""Run file-heavy examples against one real 15-minute archive per query.

The concurrency demo replays DOC and GEO responses to avoid a burst of live
requests. The basic client and standalone GEO examples exercise the live APIs.
"""

from __future__ import annotations

import runpy
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import AsyncMock, call

import pytest
import respx

from py_gdelt.endpoints import DocEndpoint, GeoEndpoint
from py_gdelt.sources.files import CORE_FILE_TYPES, FILE_TYPE_PATTERNS, FileSource


if TYPE_CHECKING:
    from datetime import datetime


EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
DATA_ROOT = "https://data.gdeltproject.org/gdeltv2/"


def _track_downloads(monkeypatch: pytest.MonkeyPatch, requested: Counter[str]) -> Counter[str]:
    """Count nonempty downloads for the slots selected by the weekly runner."""
    received: Counter[str] = Counter()
    download = FileSource.download_and_extract

    async def checked_download(
        source: FileSource, url: str, *args: object, **kwargs: object
    ) -> bytes:
        assert url in requested
        data = await download(source, url, *args, **kwargs)
        if data.strip():
            received[url] += 1
        return data

    monkeypatch.setattr(FileSource, "download_and_extract", checked_download)
    return received


@pytest.mark.asyncio
async def test_weekly_download_preserves_archive_options(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep ordinary downloads compatible and strict Mentions archive checks enabled."""
    source = FileSource()
    url = f"{DATA_ROOT}20240101000000.mentions.CSV.zip"
    download = AsyncMock(side_effect=[b" ", b"row"])
    monkeypatch.setattr(FileSource, "download_and_extract", download)
    received = _track_downloads(monkeypatch, Counter({url: 2}))

    await source.download_and_extract(url)
    await source.download_and_extract(url, strict_archive=True)

    assert download.await_args_list == [call(source, url), call(source, url, strict_archive=True)]
    assert received == {url: 1}


@pytest.mark.integration
@pytest.mark.timeout(120)
@pytest.mark.parametrize(
    "script",
    [
        "async_concurrent_example.py",
        "basic_client_usage.py",
        "events_endpoint_example.py",
        "gkg_example.py",
        "parquet_export.py",
        "query_mentions.py",
    ],
)
def test_weekly_example(script: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the actual entry point with bounded inputs and no BigQuery fallback."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GDELT_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("GDELT_FALLBACK_TO_BIGQUERY", "false")
    monkeypatch.setenv("GDELT_BIGQUERY_PROJECT", "")
    monkeypatch.setenv("GDELT_BIGQUERY_CREDENTIALS", "")

    if script == "query_mentions.py":
        from py_gdelt.sources.bigquery import BigQuerySource

        def require_credentials(*args: object, **kwargs: object) -> None:
            print("\nSKIP: examples/query_mentions.py (requires BigQuery credentials)")
            pytest.skip("requires BigQuery credentials")

        # A file-only version will run normally without touching this gate.
        monkeypatch.setattr(BigQuerySource, "__init__", require_credentials)

    requested: Counter[str] = Counter()
    received = _track_downloads(monkeypatch, requested)

    async def single_slot(
        source: FileSource,
        start_date: datetime,
        end_date: datetime,
        file_type: str,
        include_translation: bool = False,
    ) -> list[str]:
        # A row limit alone still allows prefetches and full-day scans for sparse filters.
        assert file_type in CORE_FILE_TYPES
        url = f"{DATA_ROOT}{start_date:%Y%m%d%H%M%S}{FILE_TYPE_PATTERNS[file_type]}"
        if url not in requested:
            router.get(url).pass_through()
        requested[url] += 1
        return [url]

    monkeypatch.setattr(FileSource, "get_files_for_date_range", single_slot)
    with respx.mock(assert_all_called=True) as router:
        if script == "async_concurrent_example.py":
            router.get(DocEndpoint.BASE_URL).respond(
                json={"articles": [{"url": "https://example.test/news", "title": "News"}]}
            )
            router.get(GeoEndpoint.BASE_URL).respond(json={"points": [{"lat": 45, "lon": 12}]})
        elif script == "basic_client_usage.py":
            router.get(DocEndpoint.BASE_URL).pass_through()

        runpy.run_path(str(EXAMPLES / script), run_name="__main__")

    # FileSource normally tolerates missing slots. A missing single sample would
    # mean the script never exercised its parser, even when it exited cleanly.
    assert requested
    assert received == requested
    if script == "parquet_export.py":
        import pyarrow.parquet as pq

        for dataset in ("events", "gkg", "mentions"):
            directory = tmp_path / "examples/output/parquet" / dataset
            (compacted,) = directory.glob("dt=*/part-0.parquet")
            assert pq.read_metadata(compacted).num_rows > 0
