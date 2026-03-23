from __future__ import annotations

from dataclasses import dataclass
from html import unescape
from html.parser import HTMLParser
from typing import Callable
from urllib.parse import urljoin
from urllib.request import Request, urlopen

import re

from futu_quant.alt_data.http_fetch import fetch_bytes


DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36 "
    "futu-quant-starter/0.1"
)

_DATE_PATTERNS = [
    re.compile(r"\b(\d{4}-\d{2}-\d{2})\b"),
    re.compile(r"\b(\d{4}/\d{2}/\d{2})\b"),
    re.compile(r"\b(\d{2}/\d{2}/\d{4})\b"),
]
_CODE_PATTERN = re.compile(r"\b(\d{4,5})\b")
_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")


@dataclass(slots=True)
class AnnouncementRecord:
    source: str
    title: str
    url: str
    issuer: str | None = None
    stock_code: str | None = None
    announcement_date: str | None = None
    category: str | None = None
    attachment_url: str | None = None


class _AnchorParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._in_anchor = False
        self._anchor_href: str | None = None
        self._anchor_chunks: list[str] = []
        self.anchors: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        href = dict(attrs).get("href")
        if not href:
            return
        self._in_anchor = True
        self._anchor_href = href
        self._anchor_chunks = []

    def handle_data(self, data: str) -> None:
        if self._in_anchor:
            self._anchor_chunks.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() != "a" or not self._in_anchor:
            return
        text = _SPACE_RE.sub(" ", "".join(self._anchor_chunks)).strip()
        href = self._anchor_href or ""
        if href and text:
            self.anchors.append((text, href))
        self._in_anchor = False
        self._anchor_href = None
        self._anchor_chunks = []


def fetch_html(
    url: str,
    *,
    timeout: float = 20,
    user_agent: str = DEFAULT_USER_AGENT,
    opener: Callable[[Request, float], object] | None = None,
) -> str:
    if opener is not None:
        request = Request(url, headers={"User-Agent": user_agent})
        response = opener(request, timeout)
        payload = response.read()
        return payload.decode("utf-8", errors="replace")

    payload = fetch_bytes(url, headers={"User-Agent": user_agent}, timeout=timeout)
    return payload.decode("utf-8", errors="replace")


def parse_hkex_announcements_html(
    html_text: str,
    *,
    base_url: str = "https://www.hkexnews.hk",
    source: str = "HKEX",
) -> list[AnnouncementRecord]:
    parser = _AnchorParser()
    parser.feed(html_text)

    records: list[AnnouncementRecord] = []
    seen_urls: set[str] = set()
    for title, href in parser.anchors:
        normalized_url = urljoin(base_url, href)
        if normalized_url in seen_urls:
            continue

        if not _looks_like_announcement_link(normalized_url, title):
            continue

        cleaned_title = _normalize_text(title)
        stock_code = _extract_stock_code(cleaned_title)
        ann_date = _extract_date(cleaned_title)
        issuer = _extract_issuer(cleaned_title, stock_code)
        category = _infer_category(cleaned_title)
        attachment_url = normalized_url if normalized_url.lower().endswith(".pdf") else None

        records.append(
            AnnouncementRecord(
                source=source,
                title=cleaned_title,
                url=normalized_url,
                issuer=issuer,
                stock_code=stock_code,
                announcement_date=ann_date,
                category=category,
                attachment_url=attachment_url,
            )
        )
        seen_urls.add(normalized_url)

    return records


def parse_generic_announcement_html(
    html_text: str,
    *,
    source: str,
    base_url: str,
) -> list[AnnouncementRecord]:
    parser = _AnchorParser()
    parser.feed(html_text)

    records: list[AnnouncementRecord] = []
    seen_urls: set[str] = set()
    for title, href in parser.anchors:
        normalized_url = urljoin(base_url, href)
        if normalized_url in seen_urls:
            continue
        if not _looks_like_announcement_link(normalized_url, title):
            continue

        cleaned_title = _normalize_text(title)
        records.append(
            AnnouncementRecord(
                source=source,
                title=cleaned_title,
                url=normalized_url,
                announcement_date=_extract_date(cleaned_title),
                category=_infer_category(cleaned_title),
                attachment_url=normalized_url if normalized_url.lower().endswith(".pdf") else None,
            )
        )
        seen_urls.add(normalized_url)

    return records


def get_hkex_announcements(
    listing_url: str,
    *,
    timeout: float = 20,
    user_agent: str = DEFAULT_USER_AGENT,
    opener: Callable[[Request, float], object] | None = None,
) -> list[AnnouncementRecord]:
    html_text = fetch_html(
        listing_url,
        timeout=timeout,
        user_agent=user_agent,
        opener=opener,
    )
    return parse_hkex_announcements_html(html_text, base_url=listing_url)


def _looks_like_announcement_link(url: str, title: str) -> bool:
    lowered_title = title.lower()
    lowered_url = url.lower()
    keywords = (
        "announcement",
        "report",
        "results",
        "financial",
        "interim",
        "annual",
        "press release",
        "release",
        "earnings",
        "investor update",
        "update",
        "filing",
        "presentation",
        "webcast",
    )
    if "{{" in lowered_url or "}}" in lowered_url:
        return False
    if lowered_url.endswith(".pdf"):
        return True
    if any(keyword in lowered_title for keyword in keywords):
        return True
    return "/listedco/" in lowered_url or "hkexnews" in lowered_url


def _normalize_text(value: str) -> str:
    stripped = _TAG_RE.sub(" ", unescape(value))
    return _SPACE_RE.sub(" ", stripped).strip()


def _extract_date(value: str) -> str | None:
    for pattern in _DATE_PATTERNS:
        match = pattern.search(value)
        if not match:
            continue
        raw = match.group(1)
        if "/" in raw and len(raw.split("/")[0]) == 4:
            return raw.replace("/", "-")
        if "/" in raw and len(raw.split("/")[0]) == 2:
            day, month, year = raw.split("/")
            return f"{year}-{month}-{day}"
        return raw
    return None


def _extract_stock_code(value: str) -> str | None:
    match = _CODE_PATTERN.search(value)
    if not match:
        return None
    return match.group(1).zfill(5)


def _extract_issuer(value: str, stock_code: str | None) -> str | None:
    if not value:
        return None
    candidate = value
    if stock_code:
        candidate = candidate.replace(stock_code.lstrip("0"), " ")
        candidate = candidate.replace(stock_code, " ")
    candidate = _SPACE_RE.sub(" ", candidate).strip(" -|")
    if not candidate:
        return None
    if len(candidate) > 120:
        return candidate[:120].rstrip()
    return candidate


def _infer_category(title: str) -> str | None:
    lowered = title.lower()
    if "annual" in lowered and "report" in lowered:
        return "annual_report"
    if "interim" in lowered and "report" in lowered:
        return "interim_report"
    if "press release" in lowered or "newsroom" in lowered:
        return "press_release"
    if "investor update" in lowered or lowered.endswith(" update"):
        return "investor_update"
    if "results" in lowered:
        return "results"
    if "earnings" in lowered:
        return "earnings"
    if "filing" in lowered:
        return "filing"
    if "presentation" in lowered:
        return "presentation"
    if "webcast" in lowered:
        return "webcast"
    if "announcement" in lowered:
        return "announcement"
    if "financial" in lowered:
        return "financial_update"
    return None
