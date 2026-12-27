"""Regression checks for failures previously reported as successful examples."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
import respx

from examples import (
    async_concurrent_example,
    basic_client_usage,
    context_api_example,
    download_gdelt_files,
    geo_api_example,
    tv_api_example,
)
from py_gdelt.endpoints import DocEndpoint, EventsEndpoint
from py_gdelt.exceptions import APIError, APIUnavailableError, DataError
from py_gdelt.sources import FileSource


EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
GEO_URL = "https://api.gdeltproject.org/api/v2/geo/geo"
TV_URL = "https://api.gdeltproject.org/api/v2/tv/tv"
TVAI_URL = "https://api.gdeltproject.org/api/v2/tvai/tvai"


@pytest.fixture(autouse=True)
def isolate_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GDELT_MAX_RETRIES", "1")
    monkeypatch.setenv("GDELT_BIGQUERY_PROJECT", "")
    monkeypatch.setenv("GDELT_BIGQUERY_CREDENTIALS", "")


def test_geo_route_outage_is_visible(capsys: pytest.CaptureFixture[str]) -> None:
    with respx.mock:
        route = respx.get(GEO_URL).respond(404)
        runpy.run_path(str(EXAMPLES / "geo_api_example.py"), run_name="__main__")
        assert route.call_count == 1
    assert "UNAVAILABLE: GDELT GEO 2.0 returned HTTP 404" in capsys.readouterr().out


def test_geo_timeout_is_not_a_route_outage() -> None:
    with respx.mock:
        respx.get(GEO_URL).mock(side_effect=httpx.ReadTimeout("timeout"))
        with pytest.raises(APIUnavailableError, match="timed out"):
            runpy.run_path(str(EXAMPLES / "geo_api_example.py"), run_name="__main__")


@pytest.mark.asyncio
async def test_doc_rate_limit_is_visible(capsys: pytest.CaptureFixture[str]) -> None:
    with respx.mock:
        respx.get("https://api.gdeltproject.org/api/v2/doc/doc").respond(429)
        await basic_client_usage.rest_api_usage()
    assert "UNAVAILABLE: DOC rate limit (HTTP 429)" in capsys.readouterr().out


@pytest.mark.asyncio
async def test_error_objects_are_not_successful_searches() -> None:
    error = {"error": "service temporarily unavailable"}
    with respx.mock:
        respx.get(GEO_URL).respond(json=error)
        respx.get(DocEndpoint.BASE_URL).respond(json=error)
        respx.get("https://api.gdeltproject.org/api/v2/context/context").respond(json={})
        with pytest.raises(APIError, match="GEO returned no locations"):
            await geo_api_example.main()
        with pytest.raises(APIError, match="DOC returned no articles"):
            await basic_client_usage.rest_api_usage()
        with pytest.raises(APIError, match="Context returned no articles"):
            await context_api_example.main()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [{"error": "unavailable"}, {"type": "FeatureCollection"}, {"type": "Point", "features": []}],
)
async def test_invalid_geojson_fails(payload: dict[str, object]) -> None:
    with respx.mock:
        respx.get(GEO_URL).respond(json=payload)
        with pytest.raises(APIError, match="FeatureCollection"):
            await geo_api_example.get_geojson_output()


def test_tv_and_tvai_moved_notices_are_independent(capsys: pytest.CaptureFixture[str]) -> None:
    with respx.mock:
        tv = respx.get(TV_URL).respond(html=tv_api_example.MOVED_NOTICE)
        tvai = respx.get(TVAI_URL).respond(html=tv_api_example.MOVED_NOTICE)
        runpy.run_path(str(EXAMPLES / "tv_api_example.py"), run_name="__main__")
        assert tv.call_count == tvai.call_count == 1
    output = capsys.readouterr().out
    assert "UNAVAILABLE: TV returned" in output
    assert "UNAVAILABLE: TVAI returned" in output


@pytest.mark.parametrize("url", [TV_URL, TVAI_URL])
def test_tv_html_error_fails_script(url: str) -> None:
    with respx.mock:
        if url == TVAI_URL:
            respx.get(TV_URL).respond(html=tv_api_example.MOVED_NOTICE)
        changed = tv_api_example.MOVED_NOTICE.replace(
            "tvnewsexplorer.gdeltproject.org", "example.test"
        )
        respx.get(url).respond(html=changed)
        with pytest.raises(APIError, match="Has Moved"):
            runpy.run_path(str(EXAMPLES / "tv_api_example.py"), run_name="__main__")


def test_missing_tvai_payload_after_tv_relocation_fails_script() -> None:
    with respx.mock:
        respx.get(TV_URL).respond(html=tv_api_example.MOVED_NOTICE)
        respx.get(TVAI_URL).respond(json={})
        with pytest.raises(APIError, match="TVAI returned no clips"):
            runpy.run_path(str(EXAMPLES / "tv_api_example.py"), run_name="__main__")


@pytest.mark.parametrize("name", ["events_endpoint_example.py", "basic_client_usage.py"])
def test_unexpected_error_fails_script(name: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(EventsEndpoint, "query", AsyncMock(side_effect=ValueError("broken query")))
    with respx.mock, pytest.raises(ValueError, match="broken query"):
        runpy.run_path(str(EXAMPLES / name), run_name="__main__")


def test_failed_download_fails_script(monkeypatch: pytest.MonkeyPatch) -> None:
    script = str(EXAMPLES / "download_gdelt_files.py")
    monkeypatch.setattr(sys, "argv", [script, "specific"])
    monkeypatch.setattr(
        FileSource, "download_and_extract", AsyncMock(side_effect=APIError("missing file"))
    )
    with pytest.raises(APIError, match="missing file"):
        runpy.run_path(script, run_name="__main__")


@pytest.mark.asyncio
@pytest.mark.parametrize("data", [b"", b"bad\trow", b"x\t" * 61])
async def test_invalid_events_sample_fails(data: bytes, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(FileSource, "download_and_extract", AsyncMock(return_value=data))
    with pytest.raises(DataError, match="61 fields"):
        await download_gdelt_files.download_specific_file()


@pytest.mark.asyncio
async def test_concurrent_error_surfaces_after_all_requests(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    query = AsyncMock(side_effect=[[], APIError("failed query"), []])
    monkeypatch.setattr(DocEndpoint, "query", query)
    with pytest.raises(APIError, match="failed query"):
        await async_concurrent_example.concurrent_example()
    assert query.await_count == 3
