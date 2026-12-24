"""http_fetch.py: one polite HTTPS request, shared by the downloaders of the two store records (leg N1).

Used by fdacs.py (food store permits) and tax_roll.py (business property tax roll). It asks
once and never retries by itself: whether to wait and ask again is the caller's decision,
because only the caller knows what the source's limits are (docs/access/).
"""

import http.client
import ssl
import urllib.error
import urllib.request
from urllib.parse import urlsplit

import truststore

USER_AGENT = "public-records-download/0.1"  # says that a program is asking, and names no person
TIMEOUT_SECONDS = 180
MAX_BYTES = 100_000_000                     # of one answer. The largest so far, Miami-Dade's tax roll, has under 10 million


class TooManyRequests(OSError):
    """The server answered HTTP 429, which means "slow down"."""

    def __init__(self, url: str, retry_after_seconds: int):
        super().__init__(f"the server asked for a pause of {retry_after_seconds} seconds (HTTP 429): {url}")
        self.retry_after_seconds = retry_after_seconds


class SameSiteOnly(urllib.request.HTTPRedirectHandler):
    """Refuses to be sent to another site. The access notes name the sites a program may ask, and one of them stands next to a site it may not."""

    def redirect_request(self, request, answer, code, message, headers, new_url):
        if urlsplit(new_url)[:2] != urlsplit(request.full_url)[:2]:   # the first two parts are https and the host
            raise urllib.error.HTTPError(request.full_url, code, f"sent on to another site, {new_url}", headers, answer)
        return super().redirect_request(request, answer, code, message, headers, new_url)


def fetch(url: str) -> bytes:
    """The body of one answer. Any refusal is raised, never hidden."""
    if urlsplit(url).scheme != "https":                        # any other kind of address is opened without checking who answers
        raise ValueError(f"not an https address: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json;odata=nometadata, */*;q=0.8"})
    tls = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)      # the system's list of trusted certificates, as in dbpr.py
    opener = urllib.request.build_opener(urllib.request.HTTPSHandler(context=tls), SameSiteOnly)
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            body = response.read(MAX_BYTES + 1)
            missing = response.length                          # of the bytes the server announced. A read with a limit does not raise when the connection breaks off
    except urllib.error.HTTPError as refusal:
        if refusal.code != 429:
            raise
        asked_for = refusal.headers.get("Retry-After", "")
        raise TooManyRequests(url, int(asked_for) if asked_for.isdigit() else 0) from refusal
    except http.client.HTTPException as broken:                # not an OSError, which is what the callers expect of a network failure
        raise OSError(f"the answer broke off: {url}") from broken
    if len(body) > MAX_BYTES:                                  # the rest was not read: it would fill the memory
        raise OSError(f"the answer is longer than {MAX_BYTES} bytes: {url}")
    if missing:
        raise OSError(f"the answer broke off, {missing} bytes are missing: {url}")
    return body
