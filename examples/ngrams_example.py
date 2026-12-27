#!/usr/bin/env python3
"""Query and stream GDELT NGrams 3.0 by language, article position and text."""

import asyncio
import logging
from collections import Counter
from datetime import date

from py_gdelt import GDELTClient
from py_gdelt.config import GDELTSettings
from py_gdelt.endpoints import NGramsEndpoint
from py_gdelt.filters import DateRange, NGramsFilter


logger = logging.getLogger(__name__)


async def query_climate_mentions(endpoint: NGramsEndpoint) -> None:
    """Query mentions of 'climate' in the first 30% of English articles."""
    filter_obj = NGramsFilter(
        date_range=DateRange(start=date(2026, 1, 1)),
        ngram="climate",
        language="en",
        max_position=20,
    )
    result = await endpoint.query(filter_obj)
    logger.info("Found %d climate mentions early in articles", len(result))
    for i, record in enumerate(result.data[:5], 1):
        logger.info("Record %d: '%s' at position %d", i, record.context[:80], record.position)
        logger.info("  URL: %s", record.url)


async def stream_language_diversity(endpoint: NGramsEndpoint) -> None:
    """Count languages across the first 1,000 mentions of 'peace'."""
    filter_obj = NGramsFilter(date_range=DateRange(start=date(2026, 1, 1)), ngram="peace")
    language_counts: Counter[str] = Counter()
    total_records = 0
    async for record in endpoint.stream(filter_obj):
        total_records += 1
        language_counts[record.language] += 1
        if total_records >= 1000:
            break

    logger.info("Processed %d records across %d languages", total_records, len(language_counts))
    for lang, count in language_counts.most_common(5):
        logger.info("  %s: %d mentions (%.1f%%)", lang, count, 100 * count / total_records)


async def analyze_position_distribution(endpoint: NGramsEndpoint) -> None:
    """Analyze where 'election' occurs within English articles."""
    filter_obj = NGramsFilter(
        date_range=DateRange(start=date(2026, 1, 1)),
        ngram="election",
        language="en",
    )
    early_count = middle_count = late_count = total = 0
    async for record in endpoint.stream(filter_obj):
        total += 1
        if record.is_early_in_article:
            early_count += 1
        elif record.is_late_in_article:
            late_count += 1
        else:
            middle_count += 1
        if total >= 500:
            break

    logger.info("Position distribution across %d records:", total)
    if total:
        logger.info("  Early (0-20): %d (%.1f%%)", early_count, 100 * early_count / total)
        logger.info("  Middle (30-60): %d (%.1f%%)", middle_count, 100 * middle_count / total)
        logger.info("  Late (70-90): %d (%.1f%%)", late_count, 100 * late_count / total)


def sync_example(endpoint: NGramsEndpoint) -> None:
    """Run a synchronous query in a synchronous client session."""
    filter_obj = NGramsFilter(
        date_range=DateRange(start=date(2026, 1, 1)),
        ngram="technology",
        language="en",
        max_position=20,
    )
    result = endpoint.query_sync(filter_obj)
    logger.info("Found %d technology mentions early in articles", len(result))
    for record in result.data[:3]:
        logger.info("  '%s' in %s", record.ngram, record.url)


async def main(settings: GDELTSettings) -> None:
    """Use one async client to initialize and close the shared file source."""
    async with GDELTClient(settings=settings) as client:
        await query_climate_mentions(client.ngrams)
        await stream_language_diversity(client.ngrams)
        await analyze_position_distribution(client.ngrams)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s - %(message)s")
    settings = GDELTSettings(
        cache_ttl=3600,
        max_concurrent_downloads=5,
        bigquery_project=None,
        bigquery_credentials=None,
        fallback_to_bigquery=False,
    )
    asyncio.run(main(settings))

    # The synchronous client runs its own event loop after the async session closes.
    with GDELTClient(settings=settings) as client:
        sync_example(client.ngrams)

    logger.info("All examples completed!")
