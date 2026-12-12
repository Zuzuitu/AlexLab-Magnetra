"""Opt-in authenticated, fixed-loopback TorrentX relay. Never retries or proxies arbitrary URLs."""
import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ORIGIN = "http://127.0.0.1:9696/api/search"
MAX_BYTES = 1_000_000
TOKEN = re.compile(r"[A-Za-z0-9_-]{64}")

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

class TorrentXBackend:
    def __init__(self, token, opener=None):
        if not TOKEN.fullmatch(token):
            raise ValueError("Invalid TorrentX credential")
        self._token = token
        self._opener = opener or build_opener(ProxyHandler({}), NoRedirect())

    @classmethod
    def from_credentials(cls):
        directory = os.environ.get("CREDENTIALS_DIRECTORY")
        if not directory:
            return None
        try:
            token = (Path(directory) / "torrentx-api-token").read_text(encoding="ascii").strip()
            return cls(token)
        except (OSError, UnicodeError, ValueError):
            return None

    def fetch(self, query):
        if not isinstance(query, str) or not 2 <= len(query) <= 180 or query != query.strip() or re.search(r"[\x00-\x1f\x7f]", query):
            return 400, b"", None
        request = Request(ORIGIN + "?" + urlencode({"q": query}), method="GET",
                          headers={"Authorization": "Bearer " + self._token,
                                   "Accept": "application/json", "Accept-Encoding": "identity"})
        try:
            with self._opener.open(request, timeout=20) as response:
                if response.status != 200 or "application/json" not in response.headers.get("content-type", "").lower():
                    return 502, b"", None
                if int(response.headers.get("content-length") or 0) > MAX_BYTES:
                    return 502, b"", None
                body = response.read(MAX_BYTES + 1)
                if len(body) > MAX_BYTES:
                    return 502, b"", None
                data = json.loads(body)
                if (not isinstance(data, dict) or data.get("engine") != "TorrentX" or
                    data.get("source") != "btdig" or data.get("query") != query or
                    data.get("status") not in ("ok", "empty_unverified") or
                    not isinstance(data.get("results"), list) or
                    type(data.get("count")) is not int or data["count"] != len(data["results"]) or
                    data["count"] > 60 or
                    (data["status"] == "ok") != bool(data["results"])):
                    return 502, b"", None
                return 200, body, None
        except HTTPError as exc:
            try:
                if exc.code == 429:
                    body = exc.read(2049)
                    if len(body) > 2048:
                        return 502, b"", None
                    data = json.loads(body)
                    error = data.get("error") if isinstance(data, dict) else None
                    if error not in ("LOCAL_COOLDOWN", "SOURCE_RATE_LIMIT"):
                        return 502, b"", None
                    retry = exc.headers.get("Retry-After", "")
                    retry = retry if re.fullmatch(r"[1-9][0-9]{0,11}", retry) else None
                    return 429, json.dumps({"error": error}).encode("ascii"), retry
                if exc.code in (403, 428, 503, 504):
                    return exc.code, b"", None
                return 502, b"", None
            except (ValueError, UnicodeError, OSError):
                return 502, b"", None
            finally:
                exc.close()
        except (URLError, OSError, TimeoutError):
            return 504, b"", None
        except (ValueError, UnicodeError, TypeError):
            return 502, b"", None
