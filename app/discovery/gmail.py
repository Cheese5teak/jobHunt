"""Read-only Gmail transport and one-time desktop OAuth setup."""

import base64
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import re
import secrets
import time
from urllib.parse import parse_qs, urlencode, urlsplit
import webbrowser

import httpx2 as http

from app.settings import ROOT, Settings
from .alerts import DOMAINS
from .base import SourceFailure
from .identity import digest

DIRECTORY = ROOT / "data/gmail"
SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
TOKEN_URL = "https://oauth2.googleapis.com/token"
BASE = "https://gmail.googleapis.com/gmail/v1/users/me/"
SENDERS = "{" + " ".join("from:" + d for domains in DOMAINS.values() for d in domains) + "}"
SUBJECTS = "{subject:job subject:jobs subject:emploi subject:emplois subject:poste subject:postes subject:alert subject:alerts subject:alerte subject:alertes subject:offre subject:offres subject:opportunities subject:opportunités}"


def status(settings):
    if not settings.gmail_enabled:
        return "disabled"
    if not (DIRECTORY / "credentials.json").is_file():
        return "missing_client"
    return "authorized" if (DIRECTORY / "token.json").is_file() else "connect"


def credentials():
    try:
        config = json.loads((DIRECTORY / "credentials.json").read_bytes())["installed"]
        if not config["client_id"] or not config["client_secret"]:
            raise SourceFailure("client_config")
        return {k: config[k] for k in ("client_id", "client_secret")}
    except (OSError, KeyError, TypeError, ValueError):
        raise SourceFailure("client_config") from None


def request(transport, path=None, *, form=None, params=None, token=None):
    # Fixed Google endpoints. No redirects, environment proxies or request URL logs.
    headers = {"Accept-Encoding": "identity"}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        req = http.Request("POST" if form else "GET", TOKEN_URL if form else BASE + path,
                           params=params, data=form, headers=headers,
                           extensions={"timeout": http.Timeout(15, connect=5).as_dict()})
        response = transport.handle_request(req)
        try:
            if response.status_code != 200:
                raise SourceFailure("oauth_reconnect" if form or response.status_code == 401
                                    else f"gmail_http_{response.status_code}")
            data = bytearray()
            if response.headers.get("content-encoding", "identity") != "identity":
                raise SourceFailure("unexpected_encoding")
            for chunk in response.iter_bytes():
                data.extend(chunk)
                if len(data) > 7_000_000:
                    raise SourceFailure("message_too_large")
            result = json.loads(data)
            if not isinstance(result, dict):
                raise SourceFailure("invalid_response")
            return result
        finally:
            response.close()
    except (http.HTTPError, ValueError, UnicodeError, RecursionError):
        raise SourceFailure("google_request") from None


def connect():
    client = credentials()
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    code = None

    class Callback(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(5)
            super().setup()

        def log_message(self, *args):
            pass

        def do_GET(self):
            nonlocal code
            values = parse_qs(urlsplit(self.path).query)
            if urlsplit(self.path).path != "/" or values.get("state") != [state]:
                self.send_error(400)
                return
            code = values.get("code", [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b"Return to the JobHunt terminal to check the result.")

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        redirect = f"http://127.0.0.1:{server.server_port}/"
        query = urlencode(dict(client_id=client["client_id"], redirect_uri=redirect, scope=SCOPE,
                               response_type="code", prompt="consent", state=state,
                               code_challenge=challenge, code_challenge_method="S256", access_type="offline"))
        if not webbrowser.open("https://accounts.google.com/o/oauth2/v2/auth?" + query):
            raise SourceFailure("browser_unavailable")
        server.timeout = 1
        limit = time.monotonic() + 180
        while code is None and time.monotonic() < limit:
            server.handle_request()
    if not code:
        raise SourceFailure("authorization_cancelled")
    with http.HTTPTransport(trust_env=False) as transport:
        token = request(transport, form=dict(client, code=code, code_verifier=verifier,
                        grant_type="authorization_code", redirect_uri=redirect))
    if token.get("scope") != SCOPE or not token.get("refresh_token"):
        raise SourceFailure("scope_or_token")
    temp = DIRECTORY / (secrets.token_hex(12) + ".tmp")
    try:
        temp.write_text(json.dumps({"refresh_token": token["refresh_token"]}), encoding="utf-8")
        temp.replace(DIRECTORY / "token.json")
    finally:
        temp.unlink(missing_ok=True)


class Gmail:
    def __init__(self, settings, transport):
        self.transport = transport
        try:
            refresh = json.loads((DIRECTORY / "token.json").read_bytes())["refresh_token"]
            response = request(transport, form=dict(credentials(), grant_type="refresh_token",
                                                     refresh_token=refresh))
            if response.get("scope", SCOPE) != SCOPE:
                raise SourceFailure("scope_or_token")
            self.token = response["access_token"]
            self.account = digest(self.get("profile")["emailAddress"].casefold())
        except (OSError, KeyError, ValueError, TypeError, AttributeError):
            raise SourceFailure("oauth_reconnect") from None
        self.labels = [s.strip() for s in settings.gmail_label_ids.split(",") if s.strip()]
        self.base_query = f"({settings.gmail_query.strip()})"
        self.sender_query = f"{SENDERS} {self.base_query}"
        self.query = f"{SENDERS} {SUBJECTS} {self.base_query}"
        self.scope = digest([self.account, self.labels, self.query])

    def get(self, path, **params):
        return request(self.transport, path, token=self.token, params=params)

    def ids(self, checkpoint, query=None):
        self.empty_response = False
        query = query or self.query
        if checkpoint:
            query += f" after:{checkpoint - 86400}"
        params = dict(q=query, labelIds=self.labels, maxResults=500, fields="messages/id,nextPageToken")
        pages = set()
        while True:
            try:
                result = self.get("messages", **params)
            except SourceFailure as exc:
                if exc.category != "gmail_http_204":
                    raise
                # The ID-only projection may have no fields on an empty page.
                # Ask for the count as well, but only count actual message IDs.
                try:
                    retry_params = dict(params, fields="messages/id,nextPageToken,resultSizeEstimate")
                    result = self.get("messages", **retry_params)
                except SourceFailure as retry:
                    if retry.category != "gmail_http_204" or pages:
                        raise
                    self.empty_response = True
                    return
            for msg in result.get("messages", []):
                mid = msg["id"]
                if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", mid):
                    raise SourceFailure("invalid_message_id")
                yield mid
            page = result.get("nextPageToken")
            if not page:
                return
            if page in pages or len(pages) >= 99:
                raise SourceFailure("page_limit")
            pages.add(page)
            params["pageToken"] = page

    def raw(self, mid):
        result = self.get("messages/" + mid, format="raw", fields="id,raw")
        if result.get("id") != mid:
            raise SourceFailure("message_mismatch")
        value = result["raw"]
        return base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)


if __name__ == "__main__":
    try:
        if not Settings().gmail_enabled:
            raise SourceFailure("gmail_disabled")
        connect()
        print("Gmail read-only authorization saved.")
    except (SourceFailure, OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(error.category if isinstance(error, SourceFailure) else "gmail_setup_failed") from None
