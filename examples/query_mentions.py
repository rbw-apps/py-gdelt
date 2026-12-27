"""Bounded file-backed Mentions examples.

The default examples use the public archive files and never initialize
BigQuery. Set ``use_bigquery=True`` only for an explicit event-specific query
when a BigQuery source is configured.
"""

from __future__ import annotations

import asyncio
from datetime import date

from py_gdelt import GDELTClient, GDELTSettings
from py_gdelt.filters import DateRange, EventFilter


QUERY_FILTER = EventFilter(
    date_range=DateRange(start=date(2024, 1, 1)),
    include_translated=False,
)


def _settings() -> GDELTSettings:
    """Keep the weekly example to one archive request at a time."""
    return GDELTSettings(
        bigquery_project=None,
        bigquery_credentials=None,
        fallback_to_bigquery=False,
        max_concurrent_downloads=1,
    )


async def query_mentions_batch() -> None:
    """Read a small bulk sample from the free Mentions archives."""
    async with GDELTClient(settings=_settings()) as client:
        result = await client.mentions.query(
            filter_obj=QUERY_FILTER,
            use_bigquery=False,
            limit=5,
        )

    print(f"Fetched {len(result)} Mentions from files")
    for mention in result:
        print(f"{mention.global_event_id}: {mention.source_name}")


async def stream_mentions() -> None:
    """Stream the same bounded sample without collecting a large result."""
    async with GDELTClient(settings=_settings()) as client:
        count = 0
        async for mention in client.mentions.stream(
            filter_obj=QUERY_FILTER,
            use_bigquery=False,
            limit=5,
        ):
            count += 1
            print(f"streamed {mention.global_event_id}: {mention.source_name}")

    print(f"Streamed {count} Mentions from files")


async def query_event_mentions_from_files(global_event_id: int) -> None:
    """Query one event ID from files without enabling BigQuery."""
    async with GDELTClient(settings=_settings()) as client:
        result = await client.mentions.query(
            global_event_id=global_event_id,
            filter_obj=QUERY_FILTER,
            use_bigquery=False,
            limit=5,
        )
    print(f"Event {global_event_id}: fetched {len(result)} Mentions from files")


def query_mentions_sync() -> None:
    """Run the bounded file query through the synchronous client wrapper."""
    with GDELTClient(settings=_settings()) as client:
        result = client.mentions.query_sync(
            filter_obj=QUERY_FILTER,
            use_bigquery=False,
            limit=5,
        )
    print(f"Sync query fetched {len(result)} Mentions from files")


async def main() -> None:
    """Run one bounded bulk query used by the weekly examples workflow."""
    await query_mentions_batch()


if __name__ == "__main__":
    asyncio.run(main())
