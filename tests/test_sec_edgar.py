from __future__ import annotations

import json

import pandas as pd
import pytest

from futu_quant.alt_data.http_fetch import HttpFetchError
from futu_quant.alt_data.sec_edgar import EdgarClient, EdgarRequestError, normalize_cik


def _sample_submissions_payload() -> dict:
    return {
        "cik": "0000320193",
        "entityType": "operating",
        "sic": "3571",
        "sicDescription": "Electronic Computers",
        "name": "Apple Inc.",
        "tickers": ["AAPL"],
        "exchanges": ["Nasdaq"],
        "filings": {
            "recent": {
                "accessionNumber": [
                    "0000320193-24-000001",
                    "0000320193-24-000010",
                    "0000320193-24-000020",
                    "0000320193-24-000030",
                ],
                "filingDate": ["2024-11-01", "2024-08-02", "2024-05-03", "2024-03-15"],
                "reportDate": ["2024-09-28", "2024-06-29", "2024-03-30", "2024-03-15"],
                "form": ["10-K", "10-Q", "10-Q", "8-K"],
                "primaryDocument": ["a10-k2024.htm", "a10-q2024q3.htm", "a10-q2024q2.htm", "a8-k.htm"],
                "primaryDocDescription": ["10-K", "10-Q", "10-Q", "8-K"],
                "isXBRL": [1, 1, 1, 0],
                "isInlineXBRL": [1, 1, 1, 0],
            }
        },
    }


def test_normalize_cik_formats_to_10_digits() -> None:
    assert normalize_cik("320193") == "0000320193"
    assert normalize_cik(320193) == "0000320193"
    assert normalize_cik("CIK320193") == "0000320193"


def test_normalize_cik_rejects_non_digits() -> None:
    with pytest.raises(ValueError, match="Invalid CIK"):
        normalize_cik("ABC123")


def test_get_company_metadata_parses_submissions(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = _sample_submissions_payload()
    monkeypatch.setattr(
        "futu_quant.alt_data.sec_edgar.fetch_bytes",
        lambda url, headers, timeout: json.dumps(payload).encode("utf-8"),
    )

    client = EdgarClient(user_agent="unit-test-agent@example.com")
    metadata = client.get_company_metadata("320193")

    assert metadata.cik == "0000320193"
    assert metadata.name == "Apple Inc."
    assert metadata.entity_type == "operating"
    assert metadata.sic == "3571"
    assert metadata.tickers == ["AAPL"]


def test_get_recent_filings_filters_forms_and_builds_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = _sample_submissions_payload()
    monkeypatch.setattr(
        "futu_quant.alt_data.sec_edgar.fetch_bytes",
        lambda url, headers, timeout: json.dumps(payload).encode("utf-8"),
    )

    client = EdgarClient(user_agent="unit-test-agent@example.com")
    frame = client.get_recent_filings("0000320193", forms=("10-K", "8-K"), limit=10)

    assert frame["form"].tolist() == ["10-K", "8-K"]
    assert frame.iloc[0]["filing_url"].endswith("/000032019324000001/a10-k2024.htm")
    assert frame.iloc[1]["filing_url"].endswith("/000032019324000030/a8-k.htm")
    assert pd.api.types.is_datetime64_any_dtype(frame["filingDate"])


def test_get_recent_filings_respects_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = _sample_submissions_payload()
    monkeypatch.setattr(
        "futu_quant.alt_data.sec_edgar.fetch_bytes",
        lambda url, headers, timeout: json.dumps(payload).encode("utf-8"),
    )

    client = EdgarClient(user_agent="unit-test-agent@example.com")
    frame = client.get_recent_filings("320193", forms=("10-K", "10-Q", "8-K"), limit=2)
    assert len(frame) == 2


def test_get_submissions_raises_edgar_request_error(monkeypatch: pytest.MonkeyPatch) -> None:
    def raising_fetch(url, headers, timeout):  # noqa: ANN001
        raise HttpFetchError("network down")

    monkeypatch.setattr("futu_quant.alt_data.sec_edgar.fetch_bytes", raising_fetch)
    client = EdgarClient(user_agent="unit-test-agent@example.com")
    with pytest.raises(EdgarRequestError, match="Failed to fetch SEC URL"):
        client.get_submissions("320193")
