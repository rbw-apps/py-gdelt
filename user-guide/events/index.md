# Events & Mentions

Query GDELT Events and Mentions data from files or BigQuery.

## Overview

Events are the core of GDELT - structured records of "who did what to whom, when, where, and how" extracted from global news articles.

## Basic Event Queries

```
from datetime import date, timedelta
from py_gdelt import GDELTClient
from py_gdelt.filters import DateRange, EventFilter

async with GDELTClient() as client:
    yesterday = date.today() - timedelta(days=1)

    event_filter = EventFilter(
        date_range=DateRange(start=yesterday, end=yesterday),
        actor1_country="USA",
    )

    events = await client.events.query(event_filter)
    print(f"Found {len(events)} events")
```

## Event Model

Events contain:

- **global_event_id**: Unique identifier
- **date**: Event date
- **actor1**, **actor2**: Participants (country, name, codes)
- **event_code**: CAMEO event type code
- **goldstein_scale**: Conflict/cooperation score (-10 to +10)
- **avg_tone**: Sentiment (-100 to +100)
- **action_geo**: Location information
- **source_url**: Article URL

## Filtering Options

Actor filters accept codes such as `USA` and `US`. They match actor affiliation. Use `action_country` for the location where the event happened. Dates include both endpoints and select files by their publication time in UTC. The event date inside a file can be earlier.

Use `limit` to cap the number of matches. To select individual columns, pass `columns` with `use_bigquery=True`. Projected rows are dictionaries.

### By Actors

```
event_filter = EventFilter(
    date_range=DateRange(start=date(2024, 1, 1)),
    actor1_country="USA",
    actor2_country="CHN",
)
```

### By Event Type

```
event_filter = EventFilter(
    date_range=DateRange(start=date(2024, 1, 1)),
    event_root_code="14",  # Protest
)
```

### By Tone

```
event_filter = EventFilter(
    date_range=DateRange(start=date(2024, 1, 1)),
    min_tone=-5.0,  # Negative events
    max_tone=0.0,
)
```

### By Location

```
event_filter = EventFilter(
    date_range=DateRange(start=date(2024, 1, 1)),
    action_country="US",
)
```

## Streaming Events

For large datasets, use streaming:

```
async with GDELTClient() as client:
    event_filter = EventFilter(
        date_range=DateRange(
            start=date(2024, 1, 1),
            end=date(2024, 1, 7),
        ),
    )

    async for event in client.events.stream(event_filter):
        process(event)  # Process one at a time
```

## Deduplication

GDELT often contains duplicate events. Use deduplication:

```
from py_gdelt.utils.dedup import DedupeStrategy

result = await client.events.query(
    event_filter,
    deduplicate=True,
    dedupe_strategy=DedupeStrategy.URL_DATE_LOCATION,
)
```

Available strategies:

- `URL_ONLY` - By source URL
- `URL_DATE` - By URL and date
- `URL_DATE_LOCATION` - By URL, date, and location
- `ACTOR_PAIR` - By actor pair
- `FULL` - By all fields

## Mentions

Each mention links a source document to an event. Omit the event ID to stream all mentions in a date range from public GDELT v2 files. The base installation is enough, with no Google packages or credentials.

```
from datetime import date
from py_gdelt import GDELTClient
from py_gdelt.filters import DateRange, EventFilter

window = EventFilter(
    date_range=DateRange(start=date(2024, 1, 1)),
    include_translated=False,
)

async with GDELTClient() as client:
    async for mention in client.mentions.stream(filter_obj=window):
        if mention.confidence >= 80:
            print(mention.global_event_id, mention.source_name)
```

The date range selects files by UTC publication date, including the entire end date. Omit `end` for a single day. Translated files are included by default. Mentions rejects actor, location, CAMEO and tone filters because those fields belong to Events.

Pass a global event ID to keep only matching rows. Set `use_bigquery=False` to guarantee a file query even when the client has a BigQuery project. The client downloads whole archives and filters locally, so a rare ID can require scanning the entire window. A `limit` counts matches. Use `query` for a batch that fits in memory.

```
async with GDELTClient() as client:
    result = await client.mentions.query(1149200539, window, use_bigquery=False, limit=10)
    for mention in result:
        print(mention.mention_time, mention.identifier)
```

In synchronous code, use `with GDELTClient() as client` and call `query_sync` or `stream_sync` with the same arguments. If you stop a stream early, use `contextlib.aclosing` for async streams or `contextlib.closing` for sync streams to release pending downloads promptly.

### Choosing a Mentions source

| Request                       | Default source | `use_bigquery=False` | `use_bigquery=True` |
| ----------------------------- | -------------- | -------------------- | ------------------- |
| Bulk, no ID                   | Files          | Files                | Requires an ID      |
| Event ID, no BigQuery source  | Files          | Files                | Configuration error |
| Event ID, BigQuery configured | BigQuery       | Files                | BigQuery            |

**BigQuery charges may apply to event lookups.** Existing calls with an ID and a configured BigQuery source keep using BigQuery, including calls with `columns` for projected dictionaries. Use `use_bigquery=True` to require BigQuery. Only file queries support `include_translated=False`.

Mentions never retries a failed file request through BigQuery. If a listed archive is missing, a download fails, or the parser finds a malformed row, the query raises an error. A stream may already have yielded some rows when the error occurs.

## Analytics (BigQuery)

The Events endpoint can run aggregations in BigQuery. Configure a project and credentials before running the examples. BigQuery charges may apply.

### Time Series

```
from py_gdelt import GDELTClient, TimeGranularity, EventMetric
from py_gdelt.filters import DateRange, EventFilter
from datetime import date

async with GDELTClient() as client:
    event_filter = EventFilter(
        date_range=DateRange(start=date(2024, 1, 1), end=date(2024, 3, 31)),
        actor1_country="USA",
    )

    # BigQuery filters apply before aggregation.
    # Daily event counts with 7-day moving average
    result = await client.events.time_series(
        event_filter,
        granularity=TimeGranularity.DAY,
        metrics=[EventMetric.COUNT, EventMetric.AVG_GOLDSTEIN],
        moving_average_window=7,
    )

    for bucket in result.buckets:
        print(f"{bucket['bucket']}: {bucket['count']} events, MA7={bucket.get('count_ma7')}")
```

### Trend Detection

```
    # Detect escalation/de-escalation trends
    trend = await client.events.trend(
        event_filter,
        metric=EventMetric.AVG_GOLDSTEIN,
        granularity=TimeGranularity.WEEK,
    )
    print(f"Direction: {trend.direction}, R²={trend.r_squared:.3f}")
```

### Country Comparison

```
    event_filter = EventFilter(date_range=event_filter.date_range)
    # Compare event patterns between countries
    comparison = await client.events.compare(
        event_filter,
        compare_by="Actor1CountryCode",
        values=["USA", "CHN", "RUS"],
        metric=EventMetric.COUNT,
        granularity=TimeGranularity.WEEK,
    )
    for row in comparison.rows:
        print(f"{row['bucket']}: USA={row.get('USA_count')}, CHN={row.get('CHN_count')}")
```

### Extreme Events

```
    # Find most extreme events by Goldstein scale
    extremes = await client.events.extremes(
        event_filter,
        criterion="GoldsteinScale",
        most_negative=5,
        most_positive=5,
    )
    print("Most negative:")
    for evt in extremes.most_negative:
        print(f"  {evt['GoldsteinScale']}: {evt.get('EventCode')}")
```

### Dyadic Analysis

```
    # Analyze bilateral relationship between two actors
    dyad = await client.events.dyad_analysis(
        event_filter,
        actor_a="USA",
        actor_b="RUS",
        metrics=[EventMetric.COUNT, EventMetric.AVG_GOLDSTEIN],
    )
    print(f"USA→RUS: {len(dyad.a_to_b)} periods")
    print(f"RUS→USA: {len(dyad.b_to_a)} periods")
```

All analytics methods have synchronous wrappers (e.g., `time_series_sync()`). See the [Analytics API Reference](https://rbw-apps.github.io/py-gdelt/api/analytics/index.md) for full details.

## BigQuery Fallback

For Events, a download outage raises an exception by default. Configure BigQuery to retry there if the file source fails before it yields any rows. Once the file source has yielded rows, the query raises on failure to avoid replaying the same events. BigQuery usage may incur charges.

```
settings = GDELTSettings(
    fallback_to_bigquery=True,
    bigquery_project="my-project",
)

async with GDELTClient(settings=settings) as client:
    # Automatically uses BigQuery if files unavailable
    events = await client.events.query(event_filter)
```

## Best Practices

- Use streaming for >1000 events
- Enable deduplication for cleaner data
- Use specific filters to reduce data volume
- Handle empty results gracefully
- Set appropriate date ranges (files available for 2015+)
