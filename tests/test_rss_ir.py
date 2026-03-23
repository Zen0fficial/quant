from __future__ import annotations

from datetime import datetime, timezone

import pytest

from futu_quant.alt_data.rss_ir import fetch_and_parse_feed, parse_feed


RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Example IR Feed</title>
    <link>https://example.com/investors</link>
    <lastBuildDate>Mon, 22 Mar 2026 10:00:00 GMT</lastBuildDate>
    <item>
      <title>2025 Annual Report</title>
      <link>https://example.com/reports/2025-annual</link>
      <guid>report-2025</guid>
      <pubDate>Mon, 22 Mar 2026 09:00:00 GMT</pubDate>
      <description>Annual report released.</description>
      <category>Annual Report</category>
      <category>Regulatory</category>
    </item>
  </channel>
</rss>
"""

RSS_TWO_ITEMS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Example IR Feed</title>
    <link>https://example.com/investors</link>
    <item>
      <title>Item A</title>
      <link>https://example.com/a</link>
      <guid>a</guid>
      <pubDate>Mon, 22 Mar 2026 09:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Item B</title>
      <link>https://example.com/b</link>
      <guid>b</guid>
      <pubDate>Mon, 22 Mar 2026 08:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


ATOM_XML = """<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Regulator Announcements</title>
  <link rel="alternate" href="https://reg.example.com/announcements" />
  <updated>2026-03-22T10:00:00Z</updated>
  <entry>
    <title>Form 8-K Filing</title>
    <id>tag:reg.example.com,2026:8k-001</id>
    <link rel="alternate" href="https://reg.example.com/8k/001" />
    <published>2026-03-22T08:45:00Z</published>
    <updated>2026-03-22T09:00:00Z</updated>
    <summary>Current report filing.</summary>
    <author><name>Issuer Relations</name></author>
    <category term="8-K" />
    <category term="US Filing" />
  </entry>
</feed>
"""


def test_parse_rss_feed_into_normalized_items() -> None:
    parsed = parse_feed(RSS_XML, feed_url="https://example.com/rss.xml")
    assert parsed.title == "Example IR Feed"
    assert parsed.link == "https://example.com/investors"
    assert len(parsed.items) == 1
    item = parsed.items[0]
    assert item.title == "2025 Annual Report"
    assert item.link == "https://example.com/reports/2025-annual"
    assert item.item_id == "report-2025"
    assert item.categories == ("Annual Report", "Regulatory")
    assert item.source_feed_url == "https://example.com/rss.xml"
    assert item.published_at == datetime(2026, 3, 22, 9, 0, tzinfo=timezone.utc)


def test_parse_atom_feed_into_normalized_items() -> None:
    parsed = parse_feed(ATOM_XML, feed_url="https://reg.example.com/atom")
    assert parsed.title == "Regulator Announcements"
    assert parsed.link == "https://reg.example.com/announcements"
    assert len(parsed.items) == 1
    item = parsed.items[0]
    assert item.title == "Form 8-K Filing"
    assert item.link == "https://reg.example.com/8k/001"
    assert item.item_id == "tag:reg.example.com,2026:8k-001"
    assert item.author == "Issuer Relations"
    assert item.categories == ("8-K", "US Filing")
    assert item.published_at == datetime(2026, 3, 22, 8, 45, tzinfo=timezone.utc)
    assert item.updated_at == datetime(2026, 3, 22, 9, 0, tzinfo=timezone.utc)


def test_parse_limit_applies_to_entries() -> None:
    parsed = parse_feed(RSS_TWO_ITEMS_XML, limit=1)
    assert len(parsed.items) == 1
    assert parsed.items[0].item_id == "a"


def test_fetch_and_parse_feed_with_mocked_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_fetch_bytes(url, headers, timeout):  # noqa: ANN001
        assert url == "https://example.com/rss.xml"
        assert timeout == 5.0
        assert "application/rss+xml" in headers["Accept"]
        return RSS_XML.encode("utf-8")

    monkeypatch.setattr("futu_quant.alt_data.rss_ir.fetch_bytes", fake_fetch_bytes)
    parsed = fetch_and_parse_feed("https://example.com/rss.xml", timeout=5.0)
    assert parsed.title == "Example IR Feed"
    assert parsed.items[0].source_feed_url == "https://example.com/rss.xml"
