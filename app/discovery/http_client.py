"""One bounded GET transport per source run. Live reads require an exact, locally authorized endpoint."""

from email.utils import parsedate_to_datetime
import json
import time

import httpx2 as http

from .base import SourceConfig, SourceFailure
from .identity import canonicalize
from .reporting import now


class Fetcher:
    def __init__(self, config: SourceConfig, transport=None, *,
                 clock=time.monotonic, sleep=time.sleep, wall_clock=now, approved_url=None):
        if not isinstance(transport, http.MockTransport) and not (
                isinstance(transport, http.HTTPTransport) and approved_url):
            raise SourceFailure("live_disabled")
        self.approved_url = approved_url
        self.config = config
        self.transport = transport
        self.clock, self.sleep, self.wall_clock = clock, sleep, wall_clock
        self.end = clock() + config.deadline
        self.ready = clock()

    def remaining(self):
        seconds = self.end - self.clock()
        if seconds <= 0:
            raise SourceFailure("deadline")
        return seconds

    def retry_delay(self, header, attempt):
        delay = min(self.config.retry_cap, 2 ** attempt)
        if header:
            try:
                seconds = (int(header) if header.isdecimal() else
                           (parsedate_to_datetime(header) - self.wall_clock()).total_seconds())
            except (ValueError, TypeError, OverflowError):
                raise SourceFailure("invalid_retry_after") from None
            if seconds > self.config.retry_cap or seconds >= self.remaining():
                raise SourceFailure("deferred")
            delay = max(delay, seconds)
        return delay

    def read_body(self, response):
        if response.headers.get("content-encoding", "identity").lower() != "identity":
            raise SourceFailure("unexpected_encoding")
        data = bytearray()
        chunks = [response.content] if response.is_stream_consumed else response.iter_raw()
        for chunk in chunks:
            self.remaining()
            if len(data) + len(chunk) > self.config.max_bytes:
                raise SourceFailure("response_limit")
            data.extend(chunk)
        if self.approved_url and any(word in data.lower() for word in
                                     (b"captcha", b"access denied", b"verify you are human", b"unusual traffic")):
            raise SourceFailure("blocked")
        return bytes(data)

    def read_json(self, response):
        data = self.read_body(response)
        try:
            return json.loads(data.decode("utf-8"))
        except (ValueError, RecursionError):
            raise SourceFailure("malformed_page") from None

    def get_json(self, url: str, *, page=False):
        cfg = self.config
        if self.approved_url and url != self.approved_url:
            raise SourceFailure("unapproved_url")
        try:
            canonicalize(url)
            target = http.URL(url)
        except (ValueError, http.InvalidURL):
            raise SourceFailure("invalid_url") from None
        if target.scheme != "https" or target.host != cfg.host or target.port not in (None, 443):
            raise SourceFailure("unverified_host")
        for attempt in range(cfg.attempts):
            wait = max(0, self.ready - self.clock())
            if wait >= self.remaining():
                raise SourceFailure("deadline")
            if wait:
                self.sleep(wait)
            left = self.remaining()
            timeout = http.Timeout(min(left, cfg.read), connect=min(left, cfg.connect))
            request = http.Request("GET", target, headers={"Accept-Encoding": "identity"},
                                   extensions={"timeout": timeout.as_dict()})
            self.ready = self.clock() + cfg.interval
            retry_after = None
            try:
                # Direct transport avoids redirects, cookies, proxies and HTTP client URL logs.
                response = self.transport.handle_request(request)
                try:
                    self.remaining()
                    status = response.status_code
                    if status == 200:
                        return self.read_body(response) if page else self.read_json(response)
                    if self.approved_url and status in {500, 502, 503, 504}:
                        self.read_body(response)
                    if self.approved_url and status == 429:
                        raise SourceFailure("blocked")
                    if status not in {429, 500, 502, 503, 504}:
                        raise SourceFailure(f"http_{status}")
                    retry_after = response.headers.get("retry-after")
                finally:
                    response.close()
            except (http.TimeoutException, http.NetworkError):
                pass
            except http.HTTPError:
                raise SourceFailure("transport") from None
            if attempt + 1 < cfg.attempts:
                delay = self.retry_delay(retry_after, attempt)
                self.ready = max(self.ready, self.clock() + delay)
        raise SourceFailure("retries_exhausted")
