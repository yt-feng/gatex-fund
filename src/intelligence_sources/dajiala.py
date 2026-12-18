"""Bounded alternate feed for a verified, sealed article source."""

from __future__ import annotations

import html
import http.client
import json
import os
import time
import urllib.request
from contextlib import contextmanager
from contextvars import ContextVar
from urllib.parse import parse_qsl, urlparse

from bs4 import BeautifulSoup

from .source_text import html_paragraphs
from .tikhub_backfill import (
    BackfillCandidate, BackfillError, TikHubTransportError, _NO_REDIRECT_OPENER,
    _USERNAME, _required_text, canonical_article_url,
)


current = ContextVar("article_fallback", default=None)


@contextmanager
def primary_archive(config):
    """Limit the secondary credential to the selected collection run."""
    key = os.environ.pop("DAJIALA_WECHAT_KEY", "").strip()
    if not (key and os.environ.get("SNAPSHOT_API_PROFILE") == "source-a"
            and config.get("provider", {}).get("collection_method") == "tikhub"):
        yield
        return
    client = Dajiala(config, key)
    handle = current.set(client)
    try:
        yield
    finally:
        current.reset(handle)
        if client.calls:
            print(f"stage=alternate history_count={client.pages} detail_count={client.details}", flush=True)


class Dajiala:
    def __init__(self, config, key, *, opener=None):
        profile = config["intelligence_intake"]
        provider = config["provider"]
        self.username = profile["tikhub_username"]
        self.publisher = _required_text(profile["publisher"], "publisher", 160)
        self.biz = provider["expected_biz"]
        self.alias = str(profile.get("wechat_alias") or "").strip()
        if (profile.get("enabled") is not True or profile.get("verification_status") != "verified"
                or not _USERNAME.fullmatch(self.username) or not self.biz
                or provider.get("source_name", self.publisher).strip().casefold() != self.publisher.casefold()):
            raise BackfillError("Unverified alternate archive source")
        self._key = key
        self._open = opener or _NO_REDIRECT_OPENER.open
        self.max_details = min(10, provider.get("max_new_articles_per_run", 10))
        self.pages = self.details = 0
        self.cache = {}
        self.discovery_failed = False
        self.detail_offline = False
        self.stop = False
        self._last = 0.0

    @property
    def calls(self):
        return self.pages + self.details

    def _post(self, transport, route, **params):
        if self.stop:
            raise TikHubTransportError("Alternate feed unavailable for this run")
        if route == "post_history" and self.pages < 2:
            self.pages += 1
        elif route == "article_html" and self.details < self.max_details:
            self.details += 1
        else:
            raise TikHubTransportError("Alternate feed limit reached")
        delay = self._last + 0.55 - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        remaining = min(35, transport.deadline - transport.clock())
        if remaining <= 0:
            raise TikHubTransportError("Alternate request deadline reached")
        self._last = time.monotonic()
        req = urllib.request.Request(
            "https://www.dajiala.com/fbmain/monitor/v3/" + route,
            data=json.dumps(dict(params, key=self._key, verifycode="")).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        try:
            with self._open(req, timeout=remaining) as response:
                raw = response.read(20_000_001)
                if response.status != 200 or len(raw) > 20_000_000:
                    raise ValueError
                value = json.loads(raw)
            if not isinstance(value, dict) or str(value.get("code")) != "0":
                raise ValueError
        except (ValueError, OSError, http.client.HTTPException):
            self.stop = True
            raise TikHubTransportError("Alternate article service unavailable") from None
        return value

    def check_identity(self, username, publisher):
        if (username != self.username or
                _required_text(publisher, "publisher", 160).casefold() != self.publisher.casefold()):
            raise BackfillError("Alternate publisher identity mismatch")

    def _url(self, value):
        clean = canonical_article_url(_required_text(value, "article URL", 8192))
        fields = dict(parse_qsl(urlparse(clean).query))
        if fields.get("__biz") != self.biz or not fields.get("sn"):
            raise BackfillError("Alternate article belongs to a different source or lacks a signature")
        return clean, fields

    def page(self, transport, username, offset=""):
        self.check_identity(username, self.publisher)
        if offset in self.cache:
            return self.cache[offset]
        reply = self._post(transport, "post_history", ghid=username, nickname="", url="", offset=offset)
        self.check_identity(reply.get("ghid"), reply.get("nickname"))
        rows = reply.get("data")
        end = str(reply.get("is_end"))
        cursor = reply.get("offset") or ""
        if (not isinstance(rows, list) or end not in {"0", "1", "True", "False"}
                or not isinstance(cursor, str) or len(cursor) > 2048
                or (end in {"0", "False"} and (not rows or not cursor or cursor == offset))):
            raise TikHubTransportError("Invalid alternate history page")
        candidates = []
        for row in rows:
            if not isinstance(row, dict):
                raise TikHubTransportError("Invalid alternate article entry")
            if str(row.get("item_show_type", 0)) != "0":
                continue
            url, fields = self._url(row.get("url"))
            if (str(row.get("appmsgid")) != fields["mid"] or str(row.get("position")) != fields["idx"]
                    or row.get("sn") and row["sn"] != fields["sn"]):
                raise BackfillError("Alternate article list identity mismatch")
            stamp = int(row.get("post_time") or 0)
            if stamp <= 0:
                raise BackfillError("Invalid alternate publication time")
            candidates.append(BackfillCandidate(
                _required_text(row.get("title"), "title", 300), url,
                html.unescape(str(row.get("digest") or ""))[:1000], stamp,
            ))
        self.cache[offset] = candidates, cursor, end in {"1", "True"}
        return self.cache[offset]

    def archive_page(self, transport, username, offset):
        rows, cursor, ended = self.page(transport, username, offset)
        return rows, "" if ended else "dajiala:" + cursor, ended

    def detail(self, transport, candidate):
        url, fields = self._url(candidate.source_url)
        reply = self._post(transport, "article_html", url=url)
        data = reply.get("data")
        if not isinstance(data, dict):
            raise TikHubTransportError("Invalid alternate article detail")
        self.check_identity(data.get("gh_id"), data.get("nickname"))
        alias = str(data.get("wxid") or "").strip()
        if (data.get("biz") != self.biz or self._url(data.get("article_url"))[0] != url
                or (self.alias and alias not in (self.username, self.alias))):
            raise BackfillError("Alternate article identity mismatch")
        stamp = int(data.get("post_time") or 0)
        title = _required_text(data.get("title"), "article title", 500)
        if stamp <= 0 or stamp != candidate.published_at:
            raise BackfillError("Alternate article publication time mismatch")
        raw = data.get("html")
        if not isinstance(raw, str) or not raw.strip():
            raise TikHubTransportError("Missing alternate article body")
        soup = BeautifulSoup(raw, "html.parser")
        body = soup.select_one("#js_content")
        if body is None:
            # article_html returns complete documents with the article title
            # or a bare body fragment. Reject verification and error pages.
            if (soup.select_one("form, #js_verify, #captcha, .weui-msg, .weui-msg__title") or
                    soup.html and (not soup.title or not soup.body or
                        " ".join(soup.title.get_text().split()) != title)):
                raise TikHubTransportError("Alternate service did not return an article page")
            body = soup.body or soup
        for node in body.select("script,style,noscript,head"):
            node.decompose()
        rich = body.decode_contents()
        text = "\n".join(html_paragraphs(rich))
        if not text:
            raise TikHubTransportError("Empty alternate article body")
        # Some responses return the original account id in place of the alias.
        # Resolve it only after matching the original id, publisher, biz and URL.
        content = dict(
            user_name=self.username, nick_name=self.publisher, alias=self.alias or alias,
            bizuin=self.biz, mid=fields["mid"], idx=fields["idx"], sn=fields["sn"],
            title=title, author=data.get("author") or "", create_timestamp=stamp,
            content_text=text, content_noencode=rich, content_url=url,
            cdn_url=data.get("cover_url") or "", cover=data.get("cover_url") or "",
            digest=data.get("desc") or "",
        )
        return {"code": 200, "data": {"content": content}, "provider": "dajiala"}
