"""Public Mentions file-query regression tests.

The archive fixture is the first three rows of the public
``20240101120000.mentions.CSV.zip`` archive at
https://data.gdeltproject.org/gdeltv2/20240101120000.mentions.CSV.zip.
"""

from __future__ import annotations

import asyncio
from contextlib import closing, contextmanager
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from collections.abc import Iterator

import httpx
import pytest
import respx

from py_gdelt import GDELTClient, GDELTSettings
from py_gdelt.exceptions import APIError
from py_gdelt.filters import DateRange, EventFilter
from py_gdelt.sources.files import MASTER_FILE_LIST_URL


ARCHIVE_URL = "https://data.gdeltproject.org/gdeltv2/20240101120000.mentions.CSV.zip"
MASTER_URL = "https://data.gdeltproject.org/gdeltv2/masterfilelist.txt"
FIXTURE_PATH = Path(__file__).parent / "fixtures" / "20240101120000.mentions.CSV.zip"


def _client_with_archive(
    tmp_path: Path,
) -> tuple[httpx.AsyncClient, GDELTSettings]:
    """Build a transport serving the checked-in public archive fixture."""
    archive = FIXTURE_PATH.read_bytes()

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == MASTER_URL:
            return httpx.Response(
                200,
                text=f"{len(archive)} deadbeef {ARCHIVE_URL}\n",
            )
        if str(request.url) == ARCHIVE_URL:
            return httpx.Response(200, content=archive)
        return httpx.Response(404, text=f"unexpected URL: {request.url}")

    settings = GDELTSettings(
        cache_dir=tmp_path / "cache",
        bigquery_project=None,
        bigquery_credentials=None,
        fallback_to_bigquery=False,
        max_concurrent_downloads=1,
    )
    return httpx.AsyncClient(transport=httpx.MockTransport(handler)), settings


@contextmanager
def _blocked_downloads() -> Iterator[asyncio.Event]:
    """Serve two archives while blocking the sibling until cancellation."""
    first = ARCHIVE_URL
    second = ARCHIVE_URL.replace("120000", "121500")
    started = asyncio.Event()
    finished = asyncio.Event()
    archive = FIXTURE_PATH.read_bytes()

    async def download(request: httpx.Request) -> httpx.Response:
        if str(request.url) == first:
            await asyncio.wait_for(started.wait(), timeout=3)
            return httpx.Response(200, content=archive)
        started.set()
        try:
            await asyncio.wait_for(asyncio.Event().wait(), timeout=3)
        finally:
            await asyncio.sleep(0)
            finished.set()
        pytest.fail("The second Mentions download must be cancelled")

    with respx.mock:
        respx.get(MASTER_FILE_LIST_URL).respond(
            text=f"100 hash {first}\n100 hash {second}\n",
        )
        respx.get(first).mock(side_effect=download)
        respx.get(second).mock(side_effect=download)
        yield finished


def _filter() -> EventFilter:
    """Return the one-slot fixture date range."""
    return EventFilter(
        date_range=DateRange(start=date(2024, 1, 1), end=date(2024, 1, 1)),
        include_translated=False,
    )


@pytest.mark.asyncio
async def test_public_client_queries_bulk_mentions_from_archive(tmp_path: Path) -> None:
    """Bulk file queries return typed mentions without a BigQuery dependency."""
    http_client, settings = _client_with_archive(tmp_path)
    async with http_client:
        async with GDELTClient(settings=settings, http_client=http_client) as client:
            result = await client.mentions.query(
                filter_obj=_filter(),
            )

    assert [mention.global_event_id for mention in result.data] == [
        1149207567,
        1149200539,
        1149200539,
    ]
    assert result.data[0].source_name == "kathmandupost.com"


@pytest.mark.asyncio
async def test_public_client_filters_before_limit(tmp_path: Path) -> None:
    """An event filter is applied before a bulk stream reaches its limit."""
    http_client, settings = _client_with_archive(tmp_path)
    async with http_client:
        async with GDELTClient(settings=settings, http_client=http_client) as client:
            result = await client.mentions.query(
                global_event_id=1149200539,
                filter_obj=_filter(),
                limit=1,
            )

    assert len(result) == 1
    assert result.data[0].global_event_id == 1149200539


@pytest.mark.asyncio
async def test_public_client_normalizes_padded_event_id(tmp_path: Path) -> None:
    """Numeric string IDs with whitespace match the archive's integer ID."""
    http_client, settings = _client_with_archive(tmp_path)
    async with http_client:
        async with GDELTClient(settings=settings, http_client=http_client) as client:
            result = await client.mentions.query(
                global_event_id=" 01149200539 ",
                filter_obj=_filter(),
                use_bigquery=False,
            )

    assert [mention.global_event_id for mention in result.data] == [1149200539, 1149200539]


def test_public_client_sync_query_matches_async(tmp_path: Path) -> None:
    """The synchronous wrapper uses the same file-backed implementation."""
    http_client, settings = _client_with_archive(tmp_path)
    try:
        with GDELTClient(settings=settings, http_client=http_client) as client:
            result = client.mentions.query_sync(
                filter_obj=_filter(),
                use_bigquery=False,
                limit=2,
            )
    finally:
        asyncio.run(http_client.aclose())

    assert len(result) == 2
    assert [mention.global_event_id for mention in result.data] == [1149207567, 1149200539]


@pytest.mark.asyncio
async def test_manifest_404_is_raised_before_limited_valid_archive(tmp_path: Path) -> None:
    """A manifest 404 cannot be hidden by a later valid archive or limit."""
    missing_url = ARCHIVE_URL
    valid_url = ARCHIVE_URL.replace("120000", "121500")
    archive = FIXTURE_PATH.read_bytes()
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        requested.append(url)
        if url == MASTER_URL:
            return httpx.Response(
                200,
                text=f"100 hash {missing_url}\n100 hash {valid_url}\n",
            )
        if url == missing_url:
            return httpx.Response(404, text="Not Found")
        if url == valid_url:
            return httpx.Response(200, content=archive)
        return httpx.Response(404, text=f"unexpected URL: {url}")

    settings = GDELTSettings(
        cache_dir=tmp_path / "cache",
        max_concurrent_downloads=1,
        fallback_to_bigquery=False,
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        async with GDELTClient(settings=settings, http_client=http_client) as client:
            with pytest.raises(APIError, match="File not found"):
                await client.mentions.query(
                    filter_obj=_filter(),
                    use_bigquery=False,
                    limit=1,
                )

    assert requested[-1] == missing_url


@pytest.mark.asyncio
@pytest.mark.parametrize("finish", ["query_limit", "single_anext"])
async def test_stream_limit_drains_download_cancellation(
    tmp_path: Path,
    finish: str,
) -> None:
    """A limited stream drains an in-flight sibling before yielding its last row."""
    settings = GDELTSettings(
        cache_dir=tmp_path / "cache",
        max_concurrent_downloads=2,
        fallback_to_bigquery=False,
    )
    async with httpx.AsyncClient() as http_client:
        with _blocked_downloads() as finished:
            async with GDELTClient(settings=settings, http_client=http_client) as client:
                if finish == "query_limit":
                    result = await client.mentions.query(
                        filter_obj=_filter(),
                        use_bigquery=False,
                        limit=1,
                    )
                    assert len(result) == 1
                else:
                    stream = client.mentions.stream(
                        filter_obj=_filter(),
                        use_bigquery=False,
                        limit=1,
                    )
                    first_mention = await anext(stream)
                    assert finished.is_set()
                    await stream.aclose()
                    assert first_mention.global_event_id == 1149207567
                assert finished.is_set()


def test_sync_stream_early_close_drains_download_cancellation(tmp_path: Path) -> None:
    """Closing a synchronous Mentions stream drains pending downloads."""
    settings = GDELTSettings(
        cache_dir=tmp_path / "cache",
        max_concurrent_downloads=2,
        fallback_to_bigquery=False,
    )
    with _blocked_downloads() as finished, GDELTClient(settings=settings) as client:
        with closing(client.mentions.stream_sync(_filter(), use_bigquery=False)) as rows:
            first_mention = next(rows)
            assert first_mention.global_event_id == 1149207567
        assert finished.is_set()
