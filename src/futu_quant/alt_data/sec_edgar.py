from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import pandas as pd

from futu_quant.alt_data.http_fetch import HttpFetchError, fetch_bytes


DEFAULT_SEC_BASE_URL = "https://data.sec.gov"
DEFAULT_USER_AGENT = "futu-quant-starter/0.1.0 (research@example.com)"


class EdgarRequestError(RuntimeError):
    """Raised when the SEC endpoint cannot be reached or parsed."""


@dataclass(slots=True)
class CompanyMetadata:
    cik: str
    name: str
    entity_type: str
    sic: str
    sic_description: str
    tickers: list[str]
    exchanges: list[str]


def normalize_cik(cik: str | int) -> str:
    digits = str(cik).strip()
    if digits.startswith("CIK"):
        digits = digits[3:]
    digits = digits.zfill(10)
    if not digits.isdigit():
        raise ValueError(f"Invalid CIK: {cik}")
    return digits


def _archives_filing_url(cik: str, accession_number: str, primary_document: str) -> str | None:
    if not accession_number or not primary_document:
        return None
    cik_int = str(int(cik))
    accession_no_dash = accession_number.replace("-", "")
    return (
        f"https://www.sec.gov/Archives/edgar/data/{cik_int}/"
        f"{accession_no_dash}/{primary_document}"
    )


def _recent_filings_frame(submissions: dict[str, Any]) -> pd.DataFrame:
    recent = submissions.get("filings", {}).get("recent", {})
    if not recent:
        return pd.DataFrame()

    columns = list(recent.keys())
    row_count = max((len(recent[column]) for column in columns), default=0)
    rows: list[dict[str, Any]] = []

    for index in range(row_count):
        row: dict[str, Any] = {}
        for column in columns:
            values = recent.get(column, [])
            row[column] = values[index] if index < len(values) else None
        rows.append(row)

    frame = pd.DataFrame(rows)
    if "filingDate" in frame.columns:
        frame["filingDate"] = pd.to_datetime(frame["filingDate"], errors="coerce")
    if "reportDate" in frame.columns:
        frame["reportDate"] = pd.to_datetime(frame["reportDate"], errors="coerce")
    return frame


class EdgarClient:
    """
    Minimal SEC EDGAR client for company metadata and recent filing retrieval.

    Official endpoint used:
    https://data.sec.gov/submissions/CIK##########.json
    """

    def __init__(
        self,
        *,
        user_agent: str = DEFAULT_USER_AGENT,
        base_url: str = DEFAULT_SEC_BASE_URL,
        timeout_seconds: int = 20,
    ) -> None:
        self.user_agent = user_agent
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def _get_json(self, url: str) -> dict[str, Any]:
        try:
            payload = fetch_bytes(
                url,
                headers={
                    "User-Agent": self.user_agent,
                    "Accept": "application/json",
                },
                timeout=self.timeout_seconds,
            ).decode("utf-8")
        except HttpFetchError as exc:  # pragma: no cover - exercised via tests with raising mocks
            raise EdgarRequestError(f"Failed to fetch SEC URL {url}: {exc}") from exc

        try:
            return json.loads(payload)
        except json.JSONDecodeError as exc:
            raise EdgarRequestError(f"Invalid JSON from SEC URL {url}: {exc}") from exc

    def get_submissions(self, cik: str | int) -> dict[str, Any]:
        normalized_cik = normalize_cik(cik)
        url = f"{self.base_url}/submissions/CIK{normalized_cik}.json"
        return self._get_json(url)

    def get_company_metadata(self, cik: str | int) -> CompanyMetadata:
        submissions = self.get_submissions(cik)
        return CompanyMetadata(
            cik=normalize_cik(submissions.get("cik", cik)),
            name=submissions.get("name", ""),
            entity_type=submissions.get("entityType", ""),
            sic=str(submissions.get("sic", "") or ""),
            sic_description=submissions.get("sicDescription", ""),
            tickers=list(submissions.get("tickers", []) or []),
            exchanges=list(submissions.get("exchanges", []) or []),
        )

    def get_recent_filings(
        self,
        cik: str | int,
        *,
        forms: tuple[str, ...] = ("10-K", "10-Q", "8-K"),
        limit: int = 100,
    ) -> pd.DataFrame:
        if limit <= 0:
            raise ValueError("limit must be > 0")

        submissions = self.get_submissions(cik)
        frame = _recent_filings_frame(submissions)
        if frame.empty:
            return frame

        if "form" in frame.columns:
            frame = frame[frame["form"].isin(forms)]

        cik_value = normalize_cik(submissions.get("cik", cik))
        frame["filing_url"] = frame.apply(
            lambda row: _archives_filing_url(
                cik_value,
                str(row.get("accessionNumber") or ""),
                str(row.get("primaryDocument") or ""),
            ),
            axis=1,
        )

        preferred = [
            "form",
            "filingDate",
            "reportDate",
            "acceptanceDateTime",
            "accessionNumber",
            "primaryDocument",
            "primaryDocDescription",
            "isXBRL",
            "isInlineXBRL",
            "filing_url",
        ]
        visible = [column for column in preferred if column in frame.columns]
        frame = frame[visible].sort_values("filingDate", ascending=False, na_position="last")
        return frame.head(limit).reset_index(drop=True)
