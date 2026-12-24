"""test_http_fetch.py: offline tests for src/datum/http_fetch.py, the one request the store records' downloaders share.

Run from ~/datum:  pytest tests/test_http_fetch.py
"""

import http.client
import io
import ssl
import urllib.error
import urllib.request
from email.message import Message

import pytest

from datum import http_fetch
from datum.http_fetch import USER_AGENT, SameSiteOnly, TooManyRequests, fetch


class Line(io.BytesIO):
    """The connection an answer comes over. It counts the bytes of the body that were read."""

    read_so_far = 0

    def makefile(self, _mode):
        return self

    def read(self, size=-1):
        part = super().read(size)
        self.read_so_far += len(part)
        return part


class Server:
    """Stands in for the opener that fetch builds. It keeps the handlers it was built with and the requests it got.

    head is what the server says about the body. The answer is the one Python's own http.client
    makes of it, because that class decides what a connection that breaks off looks like.
    """

    def __init__(self, monkeypatch, body: bytes = b"", code: int = 200, retry_after: str | None = None, head: str = ""):
        self.line = Line(f"HTTP/1.1 200 OK\r\n{head}\r\n".encode() + body)
        self.code, self.headers, self.asked, self.handlers = code, Message(), [], ()
        if retry_after is not None:
            self.headers["Retry-After"] = retry_after
        monkeypatch.setattr(urllib.request, "build_opener", self.build)

    def build(self, *handlers):
        self.handlers = handlers
        return self

    def open(self, request, timeout):
        self.asked.append(request)
        if self.code != 200:
            raise urllib.error.HTTPError(request.full_url, self.code, "refused", self.headers, None)
        answer = http.client.HTTPResponse(self.line)
        answer.begin()
        return answer


def test_the_body_comes_back_as_the_source_sent_it(monkeypatch):
    server = Server(monkeypatch, body=b"\x00one\r\ntwo\xff")
    assert fetch("https://example.org/file.zip") == b"\x00one\r\ntwo\xff"
    assert [request.get_header("User-agent") for request in server.asked] == [USER_AGENT]   # it says that a program is asking


def test_an_answer_without_an_end_is_not_read_to_its_end(monkeypatch):
    monkeypatch.setattr(http_fetch, "MAX_BYTES", 5)
    Server(monkeypatch, body=b"12345")
    assert fetch("https://example.org/file.zip") == b"12345"
    server = Server(monkeypatch, body=b"1" * 1000)
    with pytest.raises(OSError, match="longer than 5 bytes"):
        fetch("https://example.org/file.zip")
    assert server.line.read_so_far == 6                        # one more than allowed, to know that there is more


@pytest.mark.parametrize("head, body, problem", [
    ("Content-Length: 10\r\n", b"12345", "broke off, 5 bytes are missing"),
    ("Transfer-Encoding: chunked\r\n", b"a\r\n12345", "broke off"),   # a piece of ten bytes ("a" in base 16), of which five came
])
def test_an_answer_that_breaks_off_is_not_taken_for_a_whole_one(monkeypatch, head, body, problem):
    Server(monkeypatch, body=body, head=head)
    with pytest.raises(OSError, match=problem):
        fetch("https://example.org/file.zip")


@pytest.mark.parametrize("head, body", [("Content-Length: 5\r\n", b"12345"), ("Transfer-Encoding: chunked\r\n", b"5\r\n12345\r\n0\r\n\r\n")])
def test_a_whole_answer_that_announces_its_length_comes_back(monkeypatch, head, body):
    Server(monkeypatch, body=body, head=head)
    assert fetch("https://example.org/file.zip") == b"12345"


def test_the_certificate_and_the_host_name_are_checked(monkeypatch):
    server = Server(monkeypatch)
    fetch("https://example.org/file.zip")
    (tls,) = [handler._context for handler in server.handlers if isinstance(handler, urllib.request.HTTPSHandler)]
    assert tls.verify_mode == ssl.CERT_REQUIRED and tls.check_hostname
    assert SameSiteOnly in server.handlers


@pytest.mark.parametrize("url", ["http://example.org/file.zip", "file:///etc/hosts", "ftp://example.org/file.zip", "//example.org/file.zip"])
def test_an_address_that_is_not_https_is_never_opened(monkeypatch, url):
    server = Server(monkeypatch)
    with pytest.raises(ValueError, match="not an https address"):
        fetch(url)
    assert server.asked == []


@pytest.mark.parametrize("new_url", ["https://www.fdacs.gov/", "http://gis.fdacs.gov/mapping"])
def test_being_sent_to_another_site_or_out_of_https_is_refused(new_url):
    # docs/access/fdacs-food-permits.md: no program of Datum's requests www.fdacs.gov.
    request = urllib.request.Request("https://gis.fdacs.gov/mapping/rest")
    with pytest.raises(urllib.error.HTTPError, match="sent on to another site"):
        SameSiteOnly().redirect_request(request, None, 302, "Found", Message(), new_url)


def test_being_sent_to_another_page_of_the_same_site_is_followed():
    request = urllib.request.Request("https://gis.fdacs.gov/mapping/rest")
    assert SameSiteOnly().redirect_request(request, None, 302, "Found", Message(), "https://gis.fdacs.gov/new").full_url == "https://gis.fdacs.gov/new"


@pytest.mark.parametrize("retry_after, seconds", [("120", 120), ("Thu, 24 Dec 2026 02:00:00 GMT", 0), (None, 0)])
def test_a_request_for_a_pause_says_how_long(monkeypatch, retry_after, seconds):
    # The header may also hold a date, or be missing. Then the caller falls back on its own pause.
    Server(monkeypatch, code=429, retry_after=retry_after)
    with pytest.raises(TooManyRequests) as busy:
        fetch("https://example.org/file.zip")
    assert busy.value.retry_after_seconds == seconds


def test_any_other_refusal_is_raised_after_one_request(monkeypatch):
    server = Server(monkeypatch, code=403)
    with pytest.raises(urllib.error.HTTPError):
        fetch("https://example.org/file.zip")
    assert len(server.asked) == 1
