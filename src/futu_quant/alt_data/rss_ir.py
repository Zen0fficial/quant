from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET

from futu_quant.alt_data.http_fetch import fetch_bytes


ATOM_NS = {"atom": "http://www.w3.org/2005/Atom"}
DEFAULT_USER_AGENT = "futu-quant-alt-data/0.1 (+rss-ir)"


@dataclass(slots=True, frozen=True)
class FeedItem:
    title: str | None
    link: str | None
    item_id: str | None
    published_at: datetime | None
    updated_at: datetime | None
    summary: str | None
    author: str | None
    categories: tuple[str, ...]
    source_feed_url: str | None
    source_feed_title: str | None


@dataclass(slots=True, frozen=True)
class FeedMetadata:
    title: str | None
    link: str | None
    updated_at: datetime | None
    items: tuple[FeedItem, ...]


def fetch_feed(url: str, *, timeout: float = 10.0, user_agent: str = DEFAULT_USER_AGENT) -> bytes:
    return fetch_bytes(
        url,
        headers={
            "User-Agent": user_agent,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml",
        },
        timeout=timeout,
    )


def fetch_and_parse_feed(
    url: str,
    *,
    timeout: float = 10.0,
    user_agent: str = DEFAULT_USER_AGENT,
    limit: int | None = None,
) -> FeedMetadata:
    payload = fetch_feed(url, timeout=timeout, user_agent=user_agent)
    return parse_feed(payload, feed_url=url, limit=limit)


def parse_feed(feed_xml: str | bytes, *, feed_url: str | None = None, limit: int | None = None) -> FeedMetadata:
    root = ET.fromstring(feed_xml)
    if _is_atom(root):
        return _parse_atom(root, feed_url=feed_url, limit=limit)
    return _parse_rss(root, feed_url=feed_url, limit=limit)


def _is_atom(root: ET.Element) -> bool:
    return root.tag == "{http://www.w3.org/2005/Atom}feed" or root.tag.endswith("feed")


def _parse_rss(root: ET.Element, *, feed_url: str | None, limit: int | None) -> FeedMetadata:
    channel = root.find("channel")
    if channel is None:
        raise ValueError("Invalid RSS feed: missing channel element.")

    feed_title = _text(channel.find("title"))
    feed_link = _text(channel.find("link"))
    feed_updated = _parse_datetime(
        _text(channel.find("lastBuildDate")) or _text(channel.find("pubDate"))
    )

    raw_items = channel.findall("item")
    if limit is not None:
        raw_items = raw_items[:limit]

    items: list[FeedItem] = []
    for raw in raw_items:
        categories = tuple(
            text for text in (_text(node) for node in raw.findall("category")) if text
        )
        items.append(
            FeedItem(
                title=_text(raw.find("title")),
                link=_text(raw.find("link")),
                item_id=_text(raw.find("guid")) or _text(raw.find("link")),
                published_at=_parse_datetime(_text(raw.find("pubDate"))),
                updated_at=_parse_datetime(_text(raw.find("updated"))),
                summary=_text(raw.find("description")),
                author=_text(raw.find("author")),
                categories=categories,
                source_feed_url=feed_url,
                source_feed_title=feed_title,
            )
        )

    return FeedMetadata(
        title=feed_title,
        link=feed_link,
        updated_at=feed_updated,
        items=tuple(items),
    )


def _parse_atom(root: ET.Element, *, feed_url: str | None, limit: int | None) -> FeedMetadata:
    feed_title = _text(root.find("atom:title", ATOM_NS))
    feed_link = _atom_link(root)
    feed_updated = _parse_datetime(_text(root.find("atom:updated", ATOM_NS)))

    raw_entries = root.findall("atom:entry", ATOM_NS)
    if limit is not None:
        raw_entries = raw_entries[:limit]

    items: list[FeedItem] = []
    for raw in raw_entries:
        categories = tuple(
            term
            for term in (
                (node.attrib.get("term") or "").strip() for node in raw.findall("atom:category", ATOM_NS)
            )
            if term
        )
        author_node = raw.find("atom:author/atom:name", ATOM_NS)
        items.append(
            FeedItem(
                title=_text(raw.find("atom:title", ATOM_NS)),
                link=_atom_link(raw),
                item_id=_text(raw.find("atom:id", ATOM_NS)) or _atom_link(raw),
                published_at=_parse_datetime(_text(raw.find("atom:published", ATOM_NS))),
                updated_at=_parse_datetime(_text(raw.find("atom:updated", ATOM_NS))),
                summary=_text(raw.find("atom:summary", ATOM_NS))
                or _text(raw.find("atom:content", ATOM_NS)),
                author=_text(author_node),
                categories=categories,
                source_feed_url=feed_url,
                source_feed_title=feed_title,
            )
        )

    return FeedMetadata(
        title=feed_title,
        link=feed_link,
        updated_at=feed_updated,
        items=tuple(items),
    )


def _atom_link(element: ET.Element) -> str | None:
    links = element.findall("atom:link", ATOM_NS)
    if not links:
        return None

    for link in links:
        rel = (link.attrib.get("rel") or "alternate").lower()
        href = (link.attrib.get("href") or "").strip()
        if rel == "alternate" and href:
            return href

    href = (links[0].attrib.get("href") or "").strip()
    return href or None


def _text(node: ET.Element | None) -> str | None:
    if node is None:
        return None
    text = (node.text or "").strip()
    return text or None


def _parse_datetime(raw: str | None) -> datetime | None:
    if not raw:
        return None

    try:
        parsed = parsedate_to_datetime(raw)
        if parsed is not None:
            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        pass

    cleaned = raw.replace("Z", "+00:00")
    try:
        parsed_iso = datetime.fromisoformat(cleaned)
        if parsed_iso.tzinfo is None:
            return parsed_iso.replace(tzinfo=timezone.utc)
        return parsed_iso.astimezone(timezone.utc)
    except ValueError:
        return None
