# Feeds and filters

## Default feeds

| Source | Feed URL |
|---|---|
| TechCrunch | `https://techcrunch.com/feed/` |
| The Verge | `https://www.theverge.com/rss/index.xml` |
| Wired | `https://www.wired.com/feed/rss` |
| Ars Technica | `https://feeds.arstechnica.com/arstechnica/index` |
| Hacker News | `https://hnrss.org/frontpage` |

All feeds are public RSS/Atom feeds. The script downloads them over HTTPS with
a normal browser user agent and reads only the feed XML; it does not follow
article links.

## Custom feeds

Pass one `--feed "Name=https://..."` per feed. Any public RSS 2.0, RSS 1.0
(RDF), or Atom feed works. When any `--feed` is given, the defaults are not used.

```bash
# Example: AI-focused sources only
python3 scripts/fetch_news.py \
  --feed "Hacker News AI=https://hnrss.org/newest?q=AI" \
  --feed "VentureBeat AI=https://venturebeat.com/category/ai/feed/" \
  --hours 48 --max 15 --output articles.json
```

## Filtering

```bash
# Only AI / security stories, excluding crypto and sponsored posts
python3 scripts/fetch_news.py --include ai,openai,llm,security --exclude crypto,sponsored

# No filters (defaults)
python3 scripts/fetch_news.py
```

- Keywords are case-insensitive and match the title + description.
- `--include` keeps an article only if **any** include keyword appears.
- `--exclude` drops an article if **any** exclude keyword appears.
- `--max-per-feed` limits how many articles each source contributes (default 10).
- `--max` limits the total number of articles (default 20).
- `--hours` sets the time window relative to now (default 24).
- `--now 2026-01-15T08:00:00Z` freezes "now" for reproducible reports.
- `--feed` URLs must start with `http://` or `https://`.

## Output fields

| Field | Meaning |
|---|---|
| `generated_at` | UTC time the script ran |
| `report_date` | UTC date to use in the report title |
| `window_hours` | Time window that was applied |
| `filters` | Include/exclude keywords that were applied |
| `feeds` | Per-feed status and number of kept articles |
| `errors` | Feeds that could not be fetched or parsed |
| `count` | Number of articles returned |
| `articles` | `source`, `title`, `description`, `link`, `published` |

`published` is ISO 8601 UTC, or an empty string when a feed provides no date.

## If a feed fails

A failing feed is reported in `errors` and on stderr; the remaining feeds still
work. Common causes are a temporary network error, a feed that moved, or an
invalid XML response. Nothing breaks if one source is down.
