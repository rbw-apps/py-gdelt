"""MentionsEndpoint for querying GDELT event mentions.

This module provides the MentionsEndpoint class for accessing GDELT Mentions data,
which tracks individual mentions of events across different news sources. Each mention
links to an event via GlobalEventID.

The endpoint uses DataFetcher for file parsing and explicit BigQuery access
and converts internal _RawMention dataclasses to public Mention Pydantic models at the
yield boundary.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from py_gdelt._sync import SyncEndpoint
from py_gdelt.filters import EventFilter
from py_gdelt.models.common import FetchResult
from py_gdelt.models.events import Mention
from py_gdelt.sources.fetcher import closing_stream


if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Collection, Iterator

    from py_gdelt.config import GDELTSettings
    from py_gdelt.filters import DateRange
    from py_gdelt.models._internal import _RawMention
    from py_gdelt.sources.bigquery import BigQuerySource
    from py_gdelt.sources.fetcher import DataFetcher, ErrorPolicy
    from py_gdelt.sources.files import FileSource
    from py_gdelt.sources.metadata import QueryEstimate

__all__ = ["MentionsEndpoint"]

logger = logging.getLogger(__name__)


class MentionsEndpoint(SyncEndpoint):
    """Endpoint for querying GDELT Mentions data.

    Mentions track individual occurrences of events across different news sources.
    Each mention links to an event in the Events table via GlobalEventID and contains
    metadata about the source, timing, document position, and confidence.

    This endpoint reads Mentions archives directly for bulk queries and can use
    BigQuery explicitly for event-specific queries.

    Args:
        file_source: FileSource instance for downloading GDELT files
        bigquery_source: Optional BigQuerySource instance for explicit event queries
        settings: Optional GDELTSettings for configuration (currently unused but
            reserved for future features like caching)
        fallback_enabled: Retained for compatibility with other endpoints (default: True)
        error_policy: Compatibility-only error policy retained by the fetcher
            (default: 'warn')

    Note:
        File queries download complete date-range archives and filter event IDs
        client-side. BigQuery is never used as an automatic fallback after a
        file query starts.

    Example:
        >>> from datetime import date
        >>> from py_gdelt.filters import DateRange, EventFilter
        >>> from py_gdelt.sources import FileSource
        >>>
        >>> async with FileSource() as file_source:
        ...     endpoint = MentionsEndpoint(file_source=file_source)
        ...
        ...     filter_obj = EventFilter(
        ...         date_range=DateRange(start=date(2024, 1, 1), end=date(2024, 1, 1))
        ...     )
        ...
        ...     # Bulk file query
        ...     result = await endpoint.query(
        ...         filter_obj=filter_obj, use_bigquery=False, limit=5
        ...     )
        ...     print(f"Found {len(result)} mentions")
        ...     for mention in result:
        ...         print(mention.source_name)
        ...
        ...     # Streaming query
        ...     async for mention in endpoint.stream(
        ...         filter_obj=filter_obj, use_bigquery=False, limit=5
        ...     ):
        ...         print(mention.source_name)
    """

    def __init__(
        self,
        file_source: FileSource,
        bigquery_source: BigQuerySource | None = None,
        *,
        settings: GDELTSettings | None = None,
        fallback_enabled: bool = True,
        error_policy: ErrorPolicy = "warn",
    ) -> None:
        from py_gdelt.sources.fetcher import DataFetcher

        self._settings = settings
        self._fetcher: DataFetcher = DataFetcher(
            file_source=file_source,
            bigquery_source=bigquery_source,
            fallback_enabled=fallback_enabled,
            error_policy=error_policy,
        )

        logger.debug(
            "MentionsEndpoint initialized (fallback_enabled=%s, error_policy=%s)",
            fallback_enabled,
            error_policy,
        )

    @staticmethod
    def _normalize_query_args(
        global_event_id: int | str | EventFilter | None,
        filter_obj: object | None,
    ) -> tuple[int | str | None, EventFilter]:
        """Normalize legacy event-first and bulk filter-only call forms."""
        if isinstance(global_event_id, EventFilter):
            if filter_obj is not None:
                msg = "Pass either global_event_id or filter_obj as the first argument"
                raise TypeError(msg)
            filter_obj = global_event_id
            global_event_id = None
        if filter_obj is None:
            msg = "filter_obj is required for Mentions queries"
            raise ValueError(msg)
        if not isinstance(filter_obj, EventFilter):
            msg = "Mentions queries require an EventFilter"
            raise TypeError(msg)
        return global_event_id, filter_obj

    async def query(
        self,
        global_event_id: int | str | EventFilter | None = None,
        filter_obj: EventFilter | None = None,
        *,
        use_bigquery: bool | None = None,
        columns: Collection[str] | None = None,
        limit: int | None = None,
    ) -> FetchResult[Mention]:
        """Query mentions for an event or date range and return all results.

        This method collects all mentions into memory and returns them as a FetchResult.
        For large result sets or memory-constrained environments, use stream() instead.

        Args:
            global_event_id: Optional Global event ID to filter for (integer). Omit
                it for a bulk file query.
            filter_obj: Filter with date range for the query window
            use_bigquery: ``True`` forces BigQuery, ``False`` forces files, and
                ``None`` uses configured BigQuery for event-specific requests.
            columns: Optional collection of BigQuery column names for column projection.
                When specified, raw dicts are returned instead of Mention models.
            limit: Maximum number of mentions to return (None for unlimited)

        Returns:
            FetchResult[Mention]: Container with list of Mention objects (or raw dicts
            when ``columns`` is specified)

        Raises:
            ConfigurationError: If BigQuery not configured but required
            ValueError: If date range is invalid or too large

        Example:
            >>> filter_obj = EventFilter(
            ...     date_range=DateRange(start=date(2024, 1, 1), end=date(2024, 1, 7))
            ... )
            >>> result = await endpoint.query(123456789, filter_obj)
            >>> print(f"Complete: {result.complete}, Count: {len(result)}")
            >>> for mention in result:
            ...     print(f"{mention.source_name}: {mention.confidence}%")
        """
        rows: list[Mention] = [
            row
            async for row in self.stream(
                global_event_id=global_event_id,
                filter_obj=filter_obj,
                use_bigquery=use_bigquery,
                columns=columns,
                limit=limit,
            )
        ]

        logger.info(
            "Query complete: fetched %d mentions for event %s",
            len(rows),
            global_event_id,
        )

        return FetchResult(data=rows, failed=[])

    async def stream(
        self,
        global_event_id: int | str | EventFilter | None = None,
        filter_obj: EventFilter | None = None,
        *,
        use_bigquery: bool | None = None,
        columns: Collection[str] | None = None,
        limit: int | None = None,
    ) -> AsyncIterator[Mention]:
        """Stream mentions for an event or date range.

        This method yields mentions one at a time, converting from internal _RawMention
        to public Mention model at the yield boundary. Memory-efficient for large result sets.

        Args:
            global_event_id: Optional Global event ID to filter for (integer). Omit
                it for a bulk file stream.
            filter_obj: Filter with date range for the query window
            use_bigquery: ``True`` forces BigQuery, ``False`` forces files, and
                ``None`` uses configured BigQuery for event-specific requests.
            columns: Optional collection of BigQuery column names for column projection.
                When specified, raw dicts are yielded instead of Mention models.
            limit: Maximum number of mentions to yield (None for unlimited)

        Yields:
            Mention: Individual mention records with full type safety (or raw dicts
            when ``columns`` is specified)

        Raises:
            ConfigurationError: If BigQuery not configured but required
            ValueError: If date range is invalid or too large

        Example:
            >>> filter_obj = EventFilter(
            ...     date_range=DateRange(start=date(2024, 1, 1), end=date(2024, 1, 7))
            ... )
            >>> async for mention in endpoint.stream(123456789, filter_obj):
            ...     if mention.confidence >= 80:
            ...         print(f"High confidence: {mention.source_name}")
        """
        global_event_id, filter_obj = self._normalize_query_args(global_event_id, filter_obj)
        logger.debug(
            "Streaming mentions for event %s (date_range=%s to %s)",
            global_event_id,
            filter_obj.date_range.start,
            filter_obj.date_range.end or filter_obj.date_range.start,
        )

        # DataFetcher.fetch_mentions() yields _RawMention or projected rows.
        raw_mentions: AsyncIterator[_RawMention] = self._fetcher.fetch_mentions(
            global_event_id=global_event_id,
            filter_obj=filter_obj,
            use_bigquery=use_bigquery,
            columns=columns,
            limit=limit,
        )

        # Convert _RawMention to Mention at yield boundary
        async with closing_stream(raw_mentions):
            async for raw_mention in raw_mentions:
                if columns is not None:
                    # Column projection: yield raw dict directly
                    yield raw_mention  # type: ignore[misc]
                else:
                    mention = Mention.from_raw(raw_mention)
                    yield mention

    def query_sync(
        self,
        global_event_id: int | str | EventFilter | None = None,
        filter_obj: EventFilter | None = None,
        *,
        use_bigquery: bool | None = None,
        columns: Collection[str] | None = None,
        limit: int | None = None,
    ) -> FetchResult[Mention]:
        """Synchronous wrapper for query().

        This is a convenience method for synchronous code. It runs the async query()
        method on the session loop or a temporary standalone loop. For better performance, use the async version directly.

        Args:
            global_event_id: Optional Global event ID to filter for (integer). Omit
                it for a bulk file query.
            filter_obj: Filter with date range for the query window
            use_bigquery: ``True`` forces BigQuery, ``False`` forces files, and
                ``None`` uses configured BigQuery for event-specific requests.
            columns: Optional collection of BigQuery column names for column projection.
                When specified, raw dicts are returned instead of Mention models.
            limit: Maximum number of mentions to return (None for unlimited)

        Returns:
            FetchResult[Mention]: Container with list of Mention objects (or raw dicts
            when ``columns`` is specified)

        Raises:
            ConfigurationError: If BigQuery not configured but required
            ValueError: If date range is invalid

        Example:
            >>> filter_obj = EventFilter(
            ...     date_range=DateRange(start=date(2024, 1, 1), end=date(2024, 1, 7))
            ... )
            >>> result = endpoint.query_sync(123456789, filter_obj)
            >>> for mention in result:
            ...     print(mention.source_name)
        """
        return self._run_sync(
            self.query,
            global_event_id=global_event_id,
            filter_obj=filter_obj,
            use_bigquery=use_bigquery,
            columns=columns,
            limit=limit,
        )

    def stream_sync(
        self,
        global_event_id: int | str | EventFilter | None = None,
        filter_obj: EventFilter | None = None,
        *,
        use_bigquery: bool | None = None,
        columns: Collection[str] | None = None,
        limit: int | None = None,
    ) -> Iterator[Mention]:
        """Synchronous wrapper for stream().

        This method provides a synchronous iterator interface over async streaming.
        It internally manages the event loop and yields mentions one at a time,
        providing true streaming behavior with memory efficiency.

        Synchronous clients reuse their session loop for the whole stream.

        Args:
            global_event_id: Optional Global event ID to filter for (integer). Omit
                it for a bulk file stream.
            filter_obj: Filter with date range for the query window
            use_bigquery: ``True`` forces BigQuery, ``False`` forces files, and
                ``None`` uses configured BigQuery for event-specific requests.
            columns: Optional collection of BigQuery column names for column projection.
                When specified, raw dicts are yielded instead of Mention models.
            limit: Maximum number of mentions to yield (None for unlimited)

        Yields:
            Mention: Individual records, or projected dictionaries with ``columns``.

        Raises:
            ConfigurationError: If BigQuery not configured but required
            ValueError: If date range is invalid
            RuntimeError: If called from within an already running event loop

        Example:
            >>> filter_obj = EventFilter(
            ...     date_range=DateRange(start=date(2024, 1, 1), end=date(2024, 1, 7))
            ... )
            >>> for mention in endpoint.stream_sync(123456789, filter_obj):
            ...     print(mention.source_name)
        """
        yield from self._stream_sync(
            self.stream(
                global_event_id=global_event_id,
                filter_obj=filter_obj,
                use_bigquery=use_bigquery,
                columns=columns,
                limit=limit,
            )
        )

    async def estimate(
        self,
        global_event_id: int,
        *,
        columns: Collection[str] | None = None,
        date_range: DateRange | None = None,
        limit: int | None = None,
    ) -> QueryEstimate:
        """Estimate the cost of a Mentions query via a BigQuery dry run.

        Performs a BigQuery dry run to determine how many bytes the query would
        scan. No data is read and no charges are incurred.

        Args:
            global_event_id: Global event ID to query mentions for.
            columns: Optional column names for projection (defaults to all).
            date_range: Optional date range for partition pruning.
            limit: Maximum number of rows the query would return.

        Returns:
            QueryEstimate with estimated bytes and the query SQL.

        Raises:
            ConfigurationError: If BigQuery credentials are not configured.
            BigQueryError: If column names are invalid or the dry run fails.

        Example:
            >>> estimate = await endpoint.estimate(123456789, limit=1000)
            >>> print(f"Would scan {estimate.bytes_processed} bytes")
            >>> print(estimate.query)
        """
        from py_gdelt.exceptions import ConfigurationError

        if self._fetcher.bigquery_source is None:
            msg = (
                "Estimate queries require BigQuery credentials. "
                "Please configure GDELT_BIGQUERY_PROJECT and optionally "
                "GDELT_BIGQUERY_CREDENTIALS."
            )
            raise ConfigurationError(msg)

        columns_list = list(columns) if columns is not None else None
        return await self._fetcher.bigquery_source.estimate_mentions(
            global_event_id,
            columns=columns_list,
            date_range=date_range,
            limit=limit,
        )

    def estimate_sync(
        self,
        global_event_id: int,
        *,
        columns: Collection[str] | None = None,
        date_range: DateRange | None = None,
        limit: int | None = None,
    ) -> QueryEstimate:
        """Synchronous wrapper for estimate().

        Args:
            global_event_id: Global event ID to query mentions for.
            columns: Optional column names for projection (defaults to all).
            date_range: Optional date range for partition pruning.
            limit: Maximum number of rows the query would return.

        Returns:
            QueryEstimate with estimated bytes and the query SQL.

        Raises:
            ConfigurationError: If BigQuery credentials are not configured.
            BigQueryError: If column names are invalid or the dry run fails.
            RuntimeError: If called from within an already running event loop.

        Example:
            >>> estimate = endpoint.estimate_sync(123456789, limit=1000)
            >>> print(f"Would scan {estimate.bytes_processed} bytes")
        """
        return self._run_sync(
            self.estimate, global_event_id, columns=columns, date_range=date_range, limit=limit
        )
