from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx2 as http
import pytest

from app.discovery.base import DiscoveryPage, SourceConfig, SourceFailure
from app.discovery.http_client import Fetcher
from app.discovery.schemas import RawJobPosting
from app.discovery.service import discover

STAMP = datetime(2026, 1, 1, tzinfo=UTC)
URL = "https://board.invalid/jobs?key=private-marker"


class MockBoard:
    def __init__(self, replies, **limits):
        self.config = SourceConfig(source_name="board:alpha", host="board.invalid", **limits)
        self.time = 0
        self.requests = []
        self.cursors = []
        self.replies = iter(replies)
        self.client = Fetcher(self.config, http.MockTransport(self.respond),
                              clock=lambda: self.time, sleep=self.advance, wall_clock=lambda: STAMP)

    def advance(self, delay):
        self.time += delay

    def respond(self, request):
        assert request.method == "GET"
        assert request.extensions["timeout"]["connect"] <= 5
        assert request.extensions["timeout"]["read"] <= 15
        self.requests.append(self.time)
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, int):
            return http.Response(reply)
        if isinstance(reply, dict):
            return http.Response(200, json=reply)
        return reply

    def fetch_page(self, cursor):
        self.cursors.append(cursor)
        data = self.client.get_json(URL)
        return DiscoveryPage(postings=[RawJobPosting.model_validate(r) for r in data["items"]],
                             observed_at=STAMP, next_cursor=data.get("next"))

    def run(self, db):
        return discover(db, self, clock=lambda: self.time).summary()


def test_pages(db, posting, caplog):
    other = dict(posting, external_id="B", original_url="https://example.invalid/B")
    board = MockBoard([{"items": [posting], "next": "c"}, {"items": [posting, other]}])
    report = board.run(db)
    assert board.cursors == [None, "c"] and board.requests == [0, 1]
    assert report["created"] == 2 and report["unchanged"] == 1 and not report["failures"]
    assert "private-marker" not in str(report) + caplog.text


@pytest.mark.parametrize("reply,delay", [
    (503, 1), (http.ReadTimeout("timeout"), 1), (http.ConnectError("error"), 1),
    (http.Response(429, headers={"Retry-After": "5"}), 5),
    (http.Response(429, headers={"Retry-After": format_datetime(STAMP + timedelta(seconds=6))}), 6),
])
def test_recovery(db, posting, reply, delay):
    board = MockBoard([reply, {"items": [posting]}])
    assert board.run(db)["created"] == 1
    assert board.requests == [0, delay]


@pytest.mark.parametrize("replies,limits,error", [
    ([401], {}, "http_401"), ([403], {}, "http_403"), ([302], {}, "http_302"),
    ([502, 503, 500], {}, "retries_exhausted"),
    ([http.Response(429, headers={"Retry-After": "31"})], {}, "deferred"),
    ([http.Response(429, headers={"Retry-After": "8"})], {"deadline": 7}, "deferred"),
    ([500], {"deadline": 1}, "deadline"),
    ([http.Response(200, content=b"invalid")], {}, "malformed_page"),
    ([{"items": [{}]}], {}, "malformed_page"),
    ([{"items": []}], {"max_bytes": 2}, "response_limit"),
    ([{"items": [], "next": "repeat"}] * 2, {}, "repeated_cursor"),
    ([{"items": [], "next": "more"}], {"pages": 1}, "page_limit"),
])
def test_limits(db, replies, limits, error):
    board = MockBoard(replies, **limits)
    assert board.run(db)["failures"] == [error]
    assert len(board.requests) == len(replies)


def test_partial_and_record_cap(db, posting):
    page = {"items": [posting], "next": "more"}
    report = MockBoard([page, 403]).run(db)
    assert report["created"] == 1 and report["failures"] == ["http_403"]
    report = MockBoard([{"items": [posting, posting]}], records=1).run(db)
    assert report["unchanged"] == 1 and report["failures"] == ["record_limit"]


def test_disabled():
    board = MockBoard([])
    with pytest.raises(SourceFailure, match="live_disabled"):
        Fetcher(board.config)
    with pytest.raises(SourceFailure, match="unverified_host"):
        board.client.get_json("https://other.invalid/jobs")
