#!/usr/bin/env python3
"""Fetch recent articles from public RSS/Atom feeds.

Standard library only: no pip install needed. Outputs JSON with recent
articles sorted newest-first, after de-duplication and keyword filtering.

Examples:
    python3 fetch_news.py --hours 24 --max 20 --output articles.json
    python3 fetch_news.py --include ai,openai --exclude crypto
    python3 fetch_news.py --feed "TechCrunch=https://techcrunch.com/feed/"
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

DEFAULT_FEEDS = [
    ("TechCrunch", "https://techcrunch.com/feed/"),
    ("The Verge", "https://www.theverge.com/rss/index.xml"),
    ("Wired", "https://www.wired.com/feed/rss"),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
    ("Hacker News", "https://hnrss.org/frontpage"),
]

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 TechNewsDigest/1.0"
)
TIMEOUT_SECONDS = 20
MAX_FEED_BYTES = 5 * 1024 * 1024
MAX_DESCRIPTION_CHARS = 600
ACCEPT_HEADER = (
    "application/rss+xml, application/atom+xml, application/rdf+xml, "
    "application/xml, text/xml, */*"
)

TAG_RE = re.compile(r"<[^>]+>")
SPACE_RE = re.compile(r"\s+")
XML_ENCODING_RE = re.compile(
    rb"""<\?xml[^>]*encoding\s*=\s*["']([A-Za-z0-9._-]+)["']""", re.IGNORECASE
)


def log(message: str) -> None:
    """Write a diagnostic line to stderr so stdout stays valid JSON."""
    sys.stderr.write(message + "\n")


def clean_text(value: str | None, limit: int = MAX_DESCRIPTION_CHARS) -> str:
    """Strip HTML tags, decode entities, and collapse whitespace."""
    if not value:
        return ""
    text = html.unescape(value)
    # Drop inline scripts/styles content before removing tags.
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text)
    text = TAG_RE.sub(" ", text)
    text = html.unescape(text)
    text = SPACE_RE.sub(" ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text


def local_name(tag: str) -> str:
    """Return a tag name without its XML namespace, lower-cased."""
    return tag.rsplit("}", 1)[-1].lower()


def child_by_names(element: ET.Element, names: tuple[str, ...]) -> ET.Element | None:
    """Return the first direct child whose local name matches any of names."""
    for child in list(element):
        if local_name(child.tag) in names:
            return child
    return None


def element_text(element: ET.Element | None) -> str:
    """Return all text inside an element (handles CDATA and nested markup)."""
    if element is None:
        return ""
    return "".join(element.itertext())


def parse_published(raw: str | None) -> datetime | None:
    """Parse RFC 822 or ISO 8601 dates into an aware UTC datetime."""
    if not raw:
        return None
    value = raw.strip()
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
        if parsed is not None:
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError, IndexError):
        pass
    iso = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(iso)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def decode_feed(raw: bytes, header_charset: str | None) -> str:
    """Decode feed bytes using header charset, XML declaration, or UTF-8."""
    candidates = []
    if header_charset:
        candidates.append(header_charset)
    match = XML_ENCODING_RE.search(raw[:512])
    if match:
        try:
            candidates.append(match.group(1).decode("ascii"))
        except UnicodeDecodeError:
            pass
    candidates.extend(["utf-8", "latin-1"])
    for charset in candidates:
        try:
            return raw.decode(charset)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="replace")


def fetch_feed(url: str) -> str:
    """Download a feed over HTTP(S). Only http and https URLs are allowed."""
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError("only http(s) feed URLs are supported")
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": ACCEPT_HEADER}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        raw = response.read(MAX_FEED_BYTES)
        charset = response.headers.get_content_charset()
    return decode_feed(raw, charset)


def entry_link(entry: ET.Element) -> str:
    """Extract the article link from an RSS item or Atom entry."""
    link_el = child_by_names(entry, ("link",))
    if link_el is not None:
        href = (link_el.get("href") or "").strip()
        rel = (link_el.get("rel") or "alternate").strip().lower()
        if href and rel in ("alternate", ""):
            return href
        text = element_text(link_el).strip()
        if text:
            return text
    guid_el = child_by_names(entry, ("guid", "id"))
    if guid_el is not None:
        guid = element_text(guid_el).strip()
        if guid.lower().startswith(("http://", "https://")):
            return guid
    return ""


def parse_feed(xml_text: str, source: str) -> list[dict]:
    """Parse RSS 2.0, RSS 1.0/RDF, or Atom XML into raw article dicts."""
    root = ET.fromstring(xml_text)
    items = [
        el
        for el in root.iter()
        if local_name(el.tag) in ("item", "entry")
    ]
    articles = []
    for item in items:
        title = clean_text(element_text(child_by_names(item, ("title",))), limit=400)
        if not title:
            continue
        description = clean_text(
            element_text(
                child_by_names(
                    item, ("description", "summary", "encoded", "content")
                )
            )
        )
        # Hacker News feeds put only boilerplate URLs in the description.
        if description.startswith("Article URL:") and "Comments URL:" in description:
            description = ""
        published_raw = element_text(
            child_by_names(
                item, ("pubdate", "published", "updated", "date", "created")
            )
        ).strip()
        articles.append(
            {
                "source": source,
                "title": title,
                "description": description,
                "link": entry_link(item),
                "published_dt": parse_published(published_raw),
            }
        )
    return articles


def keyword_list(value: str | None) -> list[str]:
    """Turn a comma-separated CLI value into a lower-case keyword list."""
    if not value:
        return []
    return [part.strip().lower() for part in value.split(",") if part.strip()]


def matches_filters(article: dict, include: list[str], exclude: list[str]) -> bool:
    """Apply include/exclude keyword filters to title and description."""
    haystack = (article["title"] + " " + article["description"]).lower()
    if include and not any(keyword in haystack for keyword in include):
        return False
    if exclude and any(keyword in haystack for keyword in exclude):
        return False
    return True


def parse_feed_arg(value: str) -> tuple[str, str]:
    """Parse a 'Name=URL' feed argument."""
    if "=" not in value:
        raise argparse.ArgumentTypeError("feed must be in the form Name=https://...")
    name, url = value.split("=", 1)
    name, url = name.strip(), url.strip()
    if not name or not url.lower().startswith(("http://", "https://")):
        raise argparse.ArgumentTypeError("feed must be in the form Name=https://...")
    return name, url


def parse_now(value: str | None) -> datetime:
    """Parse the optional --now timestamp (ISO 8601, UTC assumed)."""
    if not value:
        return datetime.now(timezone.utc)
    parsed = parse_published(value)
    if parsed is None:
        raise argparse.ArgumentTypeError("--now must be an ISO timestamp, e.g. 2026-01-15T08:00:00Z")
    return parsed


def collect(
    feeds: list[tuple[str, str]],
    hours: float,
    max_per_feed: int,
    max_total: int,
    include: list[str],
    exclude: list[str],
    now: datetime,
) -> tuple[list[dict], list[dict], list[dict]]:
    """Fetch all feeds and return (articles, feed_status, errors)."""
    cutoff = now - timedelta(hours=hours)
    collected: list[dict] = []
    seen_links: set[str] = set()
    feed_status: list[dict] = []
    errors: list[dict] = []

    for name, url in feeds:
        try:
            xml_text = fetch_feed(url)
            raw_articles = parse_feed(xml_text, name)
        except (urllib.error.URLError, OSError, ET.ParseError, ValueError) as exc:
            message = f"{type(exc).__name__}: {exc}"
            errors.append({"feed": name, "url": url, "error": message})
            feed_status.append({"name": name, "url": url, "ok": False, "count": 0, "error": message})
            log(f"[warn] {name}: {message}")
            continue

        kept = 0
        for article in raw_articles:
            if kept >= max_per_feed:
                break
            published_dt = article["published_dt"]
            if published_dt is not None and published_dt < cutoff:
                continue
            link = article["link"].strip()
            dedupe_key = link.rstrip("/").lower() if link else f"title:{article['title'].lower()}"
            if dedupe_key in seen_links:
                continue
            if not matches_filters(article, include, exclude):
                continue
            seen_links.add(dedupe_key)
            collected.append(
                {
                    "source": article["source"],
                    "title": article["title"],
                    "description": article["description"],
                    "link": link,
                    "published": (
                        published_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
                        if published_dt is not None
                        else ""
                    ),
                    "_sort": published_dt.timestamp() if published_dt is not None else float("-inf"),
                }
            )
            kept += 1
        feed_status.append({"name": name, "url": url, "ok": True, "count": kept})

    collected.sort(key=lambda item: item["_sort"], reverse=True)
    collected = collected[:max_total]
    for article in collected:
        article.pop("_sort", None)
    return collected, feed_status, errors


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch recent technology articles from public RSS/Atom feeds as JSON."
    )
    parser.add_argument(
        "--feed",
        action="append",
        type=parse_feed_arg,
        default=[],
        metavar="NAME=URL",
        help="Custom feed to use instead of the defaults (repeatable).",
    )
    parser.add_argument("--hours", type=float, default=24, help="Time window in hours (default: 24).")
    parser.add_argument("--max-per-feed", type=int, default=10, help="Max articles per feed (default: 10).")
    parser.add_argument("--max", type=int, default=20, help="Max articles in total (default: 20).")
    parser.add_argument("--include", default="", help="Comma-separated keywords; keep only matching articles.")
    parser.add_argument("--exclude", default="", help="Comma-separated keywords; drop matching articles.")
    parser.add_argument(
        "--now",
        default=None,
        help="Reference time as ISO 8601 UTC (default: current time). Useful for reproducible runs.",
    )
    parser.add_argument("--output", default=None, help="Also write the JSON result to this file.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        now = parse_now(args.now)
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))
    if args.hours <= 0:
        parser.error("--hours must be greater than 0")
    if args.max_per_feed <= 0 or args.max <= 0:
        parser.error("--max-per-feed and --max must be greater than 0")

    feeds = args.feed if args.feed else DEFAULT_FEEDS
    include = keyword_list(args.include)
    exclude = keyword_list(args.exclude)

    articles, feed_status, errors = collect(
        feeds=feeds,
        hours=args.hours,
        max_per_feed=args.max_per_feed,
        max_total=args.max,
        include=include,
        exclude=exclude,
        now=now,
    )

    result = {
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "report_date": now.strftime("%Y-%m-%d"),
        "window_hours": args.hours,
        "filters": {"include": include, "exclude": exclude},
        "feeds": feed_status,
        "errors": errors,
        "count": len(articles),
        "articles": articles,
    }
    text = json.dumps(result, ensure_ascii=False, indent=2)

    if args.output:
        try:
            with open(args.output, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text + "\n")
        except OSError as exc:
            log(f"[error] could not write {args.output}: {exc}")
            return 1

    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.stdout.buffer.write(b"\n")
    sys.stdout.buffer.flush()
    log(f"[info] {len(articles)} article(s) from {len(feeds)} feed(s); {len(errors)} feed error(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
