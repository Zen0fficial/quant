from __future__ import annotations

from urllib.request import Request

from futu_quant.alt_data.hk_announcements import (
    AnnouncementRecord,
    fetch_html,
    get_hkex_announcements,
    parse_generic_announcement_html,
    parse_hkex_announcements_html,
)


class _FakeResponse:
    def __init__(self, text: str) -> None:
        self._payload = text.encode("utf-8")

    def read(self) -> bytes:
        return self._payload


def test_parse_hkex_announcements_html_extracts_metadata() -> None:
    html = """
    <html>
      <body>
        <table>
          <tr>
            <td><a href="/listedco/listconews/sehk/2026/0323/2026032300012.pdf">00700 Tencent Holdings - Annual Report 2025-12-31</a></td>
          </tr>
          <tr>
            <td><a href="/listedco/listconews/sehk/2026/0323/2026032300098.pdf">00005 HSBC Holdings - Interim Report 2026/06/30</a></td>
          </tr>
        </table>
      </body>
    </html>
    """
    records = parse_hkex_announcements_html(html)
    assert len(records) == 2
    first = records[0]
    assert first.source == "HKEX"
    assert first.stock_code == "00700"
    assert first.category == "annual_report"
    assert first.announcement_date == "2025-12-31"
    assert first.attachment_url is not None

    second = records[1]
    assert second.stock_code == "00005"
    assert second.category == "interim_report"
    assert second.announcement_date == "2026-06-30"


def test_parse_hkex_announcements_html_deduplicates_links() -> None:
    html = """
    <html><body>
      <a href="/listedco/listconews/sehk/2026/0323/2026032300012.pdf">00700 Tencent Holdings - Announcement</a>
      <a href="/listedco/listconews/sehk/2026/0323/2026032300012.pdf">00700 Tencent Holdings - Announcement</a>
    </body></html>
    """
    records = parse_hkex_announcements_html(html)
    assert len(records) == 1


def test_parse_generic_announcement_html_extracts_records() -> None:
    html = """
    <html><body>
      <ul>
        <li><a href="/investor/news/q1-results.html">Q1 Results Announcement 2026-03-20</a></li>
        <li><a href="/investor/news/ar-2025.pdf">Annual Report 2025</a></li>
        <li><a href="/products/new-launch.html">New Product Launch</a></li>
      </ul>
    </body></html>
    """
    records = parse_generic_announcement_html(
        html,
        source="IssuerIR",
        base_url="https://example.com",
    )
    assert len(records) == 2
    assert records[0].source == "IssuerIR"
    assert records[0].category == "results"
    assert records[0].announcement_date == "2026-03-20"
    assert records[1].attachment_url == "https://example.com/investor/news/ar-2025.pdf"


def test_parse_generic_announcement_html_ignores_template_links_and_captures_updates() -> None:
    html = """
    <html><body>
      <a href="{{url}}" class="module_link">View the press release</a>
      <a href="https://www.apple.com/newsroom/2020/02/investor-update-on-quarterly-guidance/">Investor Update on March Quarter Guidance</a>
    </body></html>
    """
    records = parse_generic_announcement_html(
        html,
        source="AppleIR",
        base_url="https://investor.apple.com",
    )
    assert len(records) == 1
    assert records[0].category == "investor_update"
    assert "quarterly-guidance" in records[0].url


def test_fetch_html_and_get_hkex_announcements_use_custom_opener() -> None:
    html = """
    <html><body>
      <a href="/listedco/listconews/sehk/2026/0323/2026032300012.pdf">00700 Tencent Holdings - Annual Report 2025-12-31</a>
    </body></html>
    """

    def fake_opener(request: Request, timeout: float) -> _FakeResponse:
        assert request.headers["User-agent"]
        assert timeout == 3
        return _FakeResponse(html)

    raw_html = fetch_html("https://www.hkexnews.hk", timeout=3, opener=fake_opener)
    assert "Tencent Holdings" in raw_html

    records = get_hkex_announcements("https://www.hkexnews.hk", timeout=3, opener=fake_opener)
    assert len(records) == 1
    assert isinstance(records[0], AnnouncementRecord)
    assert records[0].stock_code == "00700"
