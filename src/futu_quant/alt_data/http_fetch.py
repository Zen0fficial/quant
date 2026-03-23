from __future__ import annotations

import subprocess
from urllib.request import Request, urlopen


class HttpFetchError(RuntimeError):
    """Raised when both urllib and curl fail to retrieve a URL."""


def fetch_bytes(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 20.0,
) -> bytes:
    request = Request(url=url, headers=headers or {})
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.read()
    except Exception as urllib_exc:
        try:
            return _fetch_with_curl(url, headers=headers or {}, timeout=timeout)
        except Exception as curl_exc:
            raise HttpFetchError(
                f"Failed to fetch {url} via urllib ({urllib_exc}) and curl ({curl_exc})"
            ) from curl_exc


def _fetch_with_curl(url: str, *, headers: dict[str, str], timeout: float) -> bytes:
    command = [
        "curl",
        "--location",
        "--silent",
        "--show-error",
        "--max-time",
        str(int(timeout)),
    ]
    for key, value in headers.items():
        command.extend(["-H", f"{key}: {value}"])
    command.append(url)

    result = subprocess.run(command, capture_output=True, check=True)
    return result.stdout

