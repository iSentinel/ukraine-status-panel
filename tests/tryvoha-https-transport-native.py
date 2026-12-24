#!/usr/bin/env python3
"""Test future-only strict HTTPS response policy using fake HTTP replies."""

import argparse
from http.client import IncompleteRead
import ssl
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, HTTPSHandler
from urllib.request import Request, build_opener

from loguru import logger


URL = "https://tryvoha.online/api/v1/alerts"
BODY_LIMIT = 96 * 1024
REQUEST_TIMEOUT = 5


class NoRedirect(HTTPRedirectHandler):
    """Reject any redirect before a request can follow it elsewhere."""

    def redirect_request(self, request, file, code, message, headers, url):
        """Disallow HTTP redirect to any destination."""
        return None


def trusted_opener():
    """Create HTTPS only with system trust and no HTTP redirects."""
    context = ssl.create_default_context()
    if not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED:
        raise ValueError("TLS certificate verification is required")
    return build_opener(HTTPSHandler(context=context), NoRedirect())


def valid_media_type(value):
    """Accept JSON and at most an explicit UTF-8 charset."""
    if type(value) is not str:
        return False
    options = [part.strip().lower() for part in value.split(";")]
    return options in (["application/json"],
                       ["application/json", "charset=utf-8"])


def read_body(response):
    """Read a bounded stream regardless of short socket reads."""
    buffer = bytearray()
    while len(buffer) <= BODY_LIMIT:
        chunk = response.read(min(8192, BODY_LIMIT + 1 - len(buffer)))
        if not chunk:
            break
        if type(chunk) is not bytes:
            raise ValueError("Transport returned non-bytes")
        buffer.extend(chunk)
    if not 0 < len(buffer) <= BODY_LIMIT:
        raise ValueError("Response exceeds safe byte budget")
    return bytes(buffer)


def fetch_with(opener):
    """Validate one pinned, read-only HTTP response using an injected opener."""
    request = Request(URL, headers={"Accept": "application/json"}, method="GET")
    try:
        with opener.open(request, timeout=REQUEST_TIMEOUT) as response:
            if response.status != 200 or response.geturl() != URL:
                raise ValueError("Untrusted HTTP response or destination")
            if not valid_media_type(response.headers.get("Content-Type")):
                raise ValueError("Expected UTF-8 JSON media type")
            if response.headers.get("Content-Encoding", "identity") != "identity":
                raise ValueError("Compressed payloads not supported")
            count = response.headers.get("Content-Length")
            if count is not None and (not count.isdecimal() or len(count) > 7
                                      or int(count) > BODY_LIMIT):
                raise ValueError("Untrusted Content-Length")
            body = read_body(response)
            if count is not None and len(body) != int(count):
                raise ValueError("Body shorter than advertised")
            return body
    except (HTTPError, URLError, TimeoutError, OSError, IncompleteRead) as err:
        raise ValueError("Provider network transport unavailable") from err


class FakeResponse:
    """Finite synthetic response, with optional short reads."""

    def __init__(self, body=b"{}", status=200, headers=None, url=URL,
                 chunk_size=8192):
        """Record fixed synthetic status and payload bytes."""
        self.status = status
        self.headers = headers or {"Content-Type": "application/json"}
        self.url = url
        self.body = body
        self.offset = 0
        self.chunk_size = chunk_size

    def geturl(self):
        """Return the final URL to test redirect policy."""
        return self.url

    def read(self, size):
        """Return at most one chunk, never reading a live socket."""
        end = min(len(self.body), self.offset + self.chunk_size,
                  self.offset + size)
        part = self.body[self.offset:end]
        self.offset = end
        return part

    def __enter__(self):
        """Support a bounded context manager."""
        return self

    def __exit__(self, *_args):
        """Close a synthetic response without side effects."""
        return False


class FakeOpener:
    """Validate request properties before returning a synthetic reply."""

    def __init__(self, response):
        """Store the already prepared test response."""
        self.response = response

    def open(self, request, timeout):
        """Assert that the request is exact and uses a finite timeout."""
        assert request.full_url == URL
        assert request.get_method() == "GET"
        assert request.headers.get("Accept") == "application/json"
        assert timeout == REQUEST_TIMEOUT
        return self.response


class FailingOpener:
    """Inject transport exceptions without opening a real connection."""

    def __init__(self, failure):
        """Store one synthetic connection failure."""
        self.failure = failure

    def open(self, request, timeout):
        """Fail immediately at request initiation."""
        assert request.full_url == URL and timeout == REQUEST_TIMEOUT
        raise self.failure


class BrokenRead(FakeResponse):
    """Simulate an abrupt socket failure while streaming JSON."""

    def read(self, size):
        """Raise exactly like a failed network read."""
        raise OSError("connection reset")


def connection_failure_cases():
    """Verify that network failures become a normal unavailable status."""
    failures = [
        HTTPError(URL, 429, "rate limit", {}, None),
        URLError("temporary DNS failure"),
        TimeoutError("timed out"),
        ssl.SSLError("invalid certificate"),
        IncompleteRead(b"{}", 5),
    ]
    for failure in failures:
        try:
            fetch_with(FailingOpener(failure))
        except ValueError:
            continue
        raise AssertionError("Network exception escaped transport policy")
    expect_reject(BrokenRead())
    return len(failures) + 1


def expect_reject(response):
    """Fail the test if any bad response could reach the JSON parser."""
    try:
        fetch_with(FakeOpener(response))
    except ValueError:
        return
    raise AssertionError("Unsafe HTTP response was accepted")


def cases():
    """Check a strict read-only transport with no real network operations."""
    assert fetch_with(FakeOpener(FakeResponse())) == b"{}"
    fragmented = FakeResponse(b"0123456789", chunk_size=2)
    assert fetch_with(FakeOpener(fragmented)) == b"0123456789"
    wrong = [
        FakeResponse(status=301),
        FakeResponse(status=302),
        FakeResponse(status=429),
        FakeResponse(status=204),
        FakeResponse(url="https://other.example/api/v1/alerts"),
        FakeResponse(headers={"Content-Type": "text/html"}),
        FakeResponse(headers={"Content-Type": "application/json; charset=utf-16"}),
        FakeResponse(headers={"Content-Type": "application/json; boundary=x"}),
        FakeResponse(headers={"Content-Type": "application/json",
                              "Content-Encoding": "gzip"}),
        FakeResponse(headers={"Content-Type": "application/json",
                              "Content-Length": "999999"}),
        FakeResponse(headers={"Content-Type": "application/json",
                              "Content-Length": "NaN"}),
        FakeResponse(headers={"Content-Type": "application/json",
                              "Content-Length": "10"}),
        FakeResponse(body=b""),
        FakeResponse(body=b"x" * (BODY_LIMIT + 1)),
    ]
    for reply in wrong:
        expect_reject(reply)
    assert trusted_opener() is not None
    return 2, len(wrong) + connection_failure_cases()


def main():
    """Exercise only synthetic transport responses; leave runtime offline."""
    argparse.ArgumentParser(description=__doc__).parse_args()
    good, rejected = cases()
    logger.info(
        "TRYVOHA_HTTPS_TRANSPORT=PASS valid={} rejected={} limit={} "
        "no_network=True firmware_integration=NO_GO",
        good, rejected, BODY_LIMIT)


if __name__ == "__main__":
    main()
