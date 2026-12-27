"""Verify the weekly Bash runner with a local stand-in for uv."""

import os
import shutil
from pathlib import Path

import anyio
import pytest


RUNNER = Path(__file__).resolve().parents[2] / "scripts" / "verify_examples.sh"
pytestmark = pytest.mark.skipif(
    os.name == "nt" or not shutil.which("bash") or not shutil.which("timeout"),
    reason="The weekly Linux runner requires Bash and timeout",
)


@pytest.fixture
def runner_dir(tmp_path: Path) -> Path:
    examples = tmp_path / "examples"
    examples.mkdir()
    for name in (
        "bigquery_example.py",
        "context_api_example.py",
        "download_gdelt_files.py",
        "geo_api_example.py",
        "query_mentions.py",
        "tv_api_example.py",
    ):
        (examples / name).touch()
    uv = tmp_path / "uv"
    uv.write_text(
        """#!/usr/bin/env bash
set -eu
[[ -z "$GDELT_BIGQUERY_PROJECT" && -z "$GDELT_BIGQUERY_CREDENTIALS" ]]
[[ "$GDELT_FALLBACK_TO_BIGQUERY" == false ]]
case "$*" in
    *pytest*query_mentions.py*)
        echo "SKIP: examples/query_mentions.py (requires BigQuery credentials)" ;;
    *bigquery_example.py*|*query_mentions.py*) exit 99 ;;
    *geo_api_example.py*) echo "UNAVAILABLE: HTTP 404" ;;
    *context_api_example.py*)
        if [[ "$FAIL" == 1 ]]; then
            printf '%60000s\\n' 'large log' >&2
            echo "first diagnostic" >&2
            exit 7
        fi ;;
    *tv_api_example.py*)
        if [[ "$FAIL" == 1 ]]; then
            echo "later diagnostic"
            exit 8
        fi ;;
esac
"""
    )
    uv.chmod(0o700)
    return tmp_path


@pytest.mark.asyncio
@pytest.mark.timeout(15)
@pytest.mark.parametrize("fail", [False, True])
async def test_weekly_report(runner_dir: Path, *, fail: bool) -> None:
    result = await anyio.run_process(
        ["bash", RUNNER],
        cwd=runner_dir,
        env={
            "PATH": f"{runner_dir}{os.pathsep}{os.environ['PATH']}",
            "GDELT_BIGQUERY_PROJECT": "configured-project",
            "GDELT_BIGQUERY_CREDENTIALS": "configured.json",
            "GDELT_FALLBACK_TO_BIGQUERY": "true",
            "FAIL": str(int(fail)),
        },
        check=False,
    )
    report = result.stdout.decode()
    assert "SKIP: examples/bigquery_example.py" in report
    assert "SKIP: examples/query_mentions.py (requires BigQuery credentials)" in report
    assert "SUCCESS: examples/query_mentions.py" not in report
    assert "SUCCESS: examples/download_gdelt_files.py" in report
    assert "UPSTREAM UNAVAILABLE: examples/geo_api_example.py" in report
    assert "UNAVAILABLE: HTTP 404" in report
    assert "SUCCESS: examples/geo_api_example.py" not in report
    if fail:
        assert result.returncode != 0
        assert len(report) <= 50_000
        assert "FAILED: examples/context_api_example.py (exit code: 7)" in report
        assert "first diagnostic" in report
        assert "FAILED: examples/tv_api_example.py (exit code: 8)" in report
        assert "later diagnostic" in report
    else:
        assert result.returncode == 0, result.stderr.decode()
        assert "FAILED:" not in report
