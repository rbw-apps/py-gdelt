"""Query and stream GKG (Global Knowledge Graph) files with async and sync clients."""

import asyncio
from datetime import date

from py_gdelt import GDELTClient
from py_gdelt.config import GDELTSettings
from py_gdelt.endpoints.gkg import GKGEndpoint
from py_gdelt.filters import DateRange, GKGFilter


async def async_query_example(endpoint: GKGEndpoint) -> None:
    """Find up to five climate change articles with nonnegative tone."""
    print("=== Async Query Example ===\n")
    filter_obj = GKGFilter(
        date_range=DateRange(start=date(2026, 1, 1)),
        themes=["ENV_CLIMATECHANGE"],
        min_tone=0.0,
    )
    result = await endpoint.query(filter_obj, limit=5)

    print(f"Fetched {len(result)} GKG records")
    print(f"Query complete: {result.complete}\n")
    for i, record in enumerate(result.data, 1):
        print(f"\nRecord {i}:")
        print(f"  ID: {record.record_id}")
        print(f"  Source: {record.source_name}")
        print(f"  URL: {record.source_url}")
        print(f"  Primary Theme: {record.primary_theme}")
        if record.tone:
            print(f"  Tone: {record.tone.tone:.2f}")
        print(f"  Has Quotations: {record.has_quotations}")
        print(f"  # Themes: {len(record.themes)}")
        print(f"  # Persons: {len(record.persons)}")
        print(f"  # Organizations: {len(record.organizations)}")
        print(f"  # Locations: {len(record.locations)}")


async def async_stream_example(endpoint: GKGEndpoint) -> None:
    """Stream articles mentioning the United Nations."""
    print("\n\n=== Async Stream Example ===\n")
    filter_obj = GKGFilter(
        date_range=DateRange(start=date(2026, 1, 1)),
        organizations=["United Nations"],
    )
    count = 0
    async for record in endpoint.stream(filter_obj, limit=10):
        count += 1
        print(f"Processing record {count}: {record.record_id}")
        for quote in record.quotations[:2]:
            print(f"  Quote: {quote.quote[:100]}...")

    print(f"\nProcessed {count} records via streaming")


def sync_query_example(endpoint: GKGEndpoint) -> None:
    """Show the themes in the first stock market article."""
    print("\n\n=== Sync Query Example ===\n")
    filter_obj = GKGFilter(
        date_range=DateRange(start=date(2026, 1, 1)),
        themes=["ECON_STOCKMARKET"],
    )
    result = endpoint.query_sync(filter_obj, limit=1)
    print(f"Fetched {len(result)} records synchronously")
    if result.data:
        print("\nFirst record themes:")
        for theme in result.data[0].themes[:5]:
            print(f"  - {theme.name} (offset: {theme.offset})")


def sync_stream_example(endpoint: GKGEndpoint) -> None:
    """Stream articles mentioning US locations."""
    print("\n\n=== Sync Stream Example ===\n")
    filter_obj = GKGFilter(date_range=DateRange(start=date(2026, 1, 1)), country="USA")
    count = 0
    for record in endpoint.stream_sync(filter_obj, limit=5):
        count += 1
        print(f"Record {count}: {record.source_name}")

    print(f"\nStreamed {count} records synchronously")


async def main(settings: GDELTSettings) -> None:
    """Run both async examples in one session."""
    async with GDELTClient(settings=settings) as client:
        await async_query_example(client.gkg)
        await async_stream_example(client.gkg)


if __name__ == "__main__":
    # Use only public files, even if BigQuery is configured in the environment.
    settings = GDELTSettings(
        bigquery_project=None, bigquery_credentials=None, fallback_to_bigquery=False
    )
    asyncio.run(main(settings))

    # Synchronous client sessions own their event loop.
    with GDELTClient(settings=settings) as client:
        sync_query_example(client.gkg)
        sync_stream_example(client.gkg)

    print("\n\n=== All examples completed! ===")
