"""Offline checks for the alternate article feed."""

import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from intelligence_sources.dajiala import (
    BackfillCandidate, BackfillError, Dajiala, TikHubTransportError,
)


USER = "gh_fixture123"
URL = "https://mp.weixin.qq.com/s?__biz=fixture%3D%3D&mid=123&idx=2&sn=signature"
DISCOVERY = URL.replace("https:", "http:").replace("&", "&amp;") + "&amp;scene=9#rd"
STAMP = 1780000000
ARTICLE = BackfillCandidate("Sample", DISCOVERY, "Summary", STAMP)
CONFIG = {
    "intelligence_intake": {
        "enabled": True, "verification_status": "verified", "publisher": "Fixture",
        "tikhub_username": USER, "wechat_alias": "fixture_alias",
    },
    "provider": {"expected_biz": "fixture==", "max_new_articles_per_run": 1},
}


def response(payload):
    reply = io.BytesIO(json.dumps(payload).encode())
    reply.status = 200
    return reply


def page(**changes):
    row = dict(url=DISCOVERY, appmsgid=123, position=2, sn="signature", item_show_type="0",
               title="Sample", digest="A &amp; B", post_time=STAMP)
    return dict(dict(code=0, ghid=USER, nickname="Fixture", offset="cursor", is_end="0",
                     data=[{"item_show_type": 5}, row, {"item_show_type": "8"}]), **changes)


def detail(**changes):
    data = dict(gh_id=USER, nickname="Fixture", wxid=USER, biz="fixture==", article_url=URL,
                title="Sample", post_time=STAMP,
                html='<body>Ignore<div id="js_content"><style>bad</style><p>A <b>test</b>.</p>'
                     '<script>bad</script><p>Last &amp; final.</p></div>Ignore</body>')
    return {"code": 0, "data": dict(data, **changes)}


@patch("intelligence_sources.dajiala.time.sleep", lambda _: None)
class DajialaTests(unittest.TestCase):
    def setUp(self):
        self.transport = SimpleNamespace(clock=lambda: 10, deadline=25, token="primary-fixture")

    def client(self, *replies):
        self.open = Mock(side_effect=[response(reply) for reply in replies])
        return Dajiala(CONFIG, "alternate-fixture", opener=self.open)

    def test_history_filters_media_and_reuses_page_without_spending_quota(self):
        client = self.client(page(), page(data=[], is_end="1", offset=""))
        first = client.page(self.transport, USER)
        self.assertEqual(first, ([BackfillCandidate("Sample", URL, "A & B", STAMP)], "cursor", False))
        self.assertEqual(client.page(self.transport, USER), first)
        self.assertEqual(client.page(self.transport, USER, first[1]), ([], "", True))
        with self.assertRaises(TikHubTransportError):
            client.page(self.transport, USER, "third")
        self.assertEqual(self.open.call_count, 2)
        self.assertEqual([json.loads(c.args[0].data)["offset"] for c in self.open.call_args_list],
                         ["", "cursor"])

    def test_requests_use_only_alternate_json_auth_and_clean_signed_url(self):
        client = self.client(page(), detail())
        client.page(self.transport, USER)
        content = client.detail(self.transport, ARTICLE)["data"]["content"]
        for call, route in zip(self.open.call_args_list, ("post_history", "article_html")):
            req = call.args[0]
            self.assertEqual(req.full_url, "https://www.dajiala.com/fbmain/monitor/v3/" + route)
            self.assertEqual(req.get_method(), "POST")
            self.assertFalse(req.has_header("Authorization"))
            self.assertNotIn(b"primary-fixture", req.data)
            self.assertEqual(json.loads(req.data)["key"], "alternate-fixture")
            self.assertEqual(call.kwargs["timeout"], 15)
        self.assertEqual(json.loads(self.open.call_args.args[0].data)["url"], URL)
        self.assertEqual(content["content_text"], "A test.\nLast & final.")
        self.assertIn("<b>test</b>", content["content_noencode"])
        self.assertNotIn("bad", content["content_noencode"])
        self.assertEqual(content["alias"], "fixture_alias")
        with self.assertRaises(TikHubTransportError):
            client.detail(self.transport, ARTICLE)
        self.assertEqual(self.open.call_count, 2)

    def test_bad_history_identity_and_nonadvancing_cursor(self):
        for bad in [page(ghid="gh_other"), page(nickname="Other")]:
            with self.assertRaises(BackfillError):
                self.client(bad).page(self.transport, USER)
        for field, value in (("position", 1), ("appmsgid", 42), ("sn", "other"),
                             ("url", URL.split("&sn")[0]), ("url", URL.replace("fixture", "other"))):
            bad = page()
            bad["data"][1][field] = value
            with self.subTest(field=field), self.assertRaises(BackfillError):
                self.client(bad).page(self.transport, USER)
        for bad in [page(), page(offset=""), page(data=[]), page(is_end="unknown")]:
            with self.assertRaises(TikHubTransportError):
                self.client(bad).page(self.transport, USER, "cursor")

    def test_detail_rejects_changed_identity_or_missing_body(self):
        for field, value in (("gh_id", "gh_other"), ("nickname", "Other"), ("wxid", "other"),
                             ("biz", "other"), ("post_time", STAMP + 1),
                             ("article_url", URL.replace("mid=123", "mid=124"))):
            with self.subTest(field=field), self.assertRaises(BackfillError):
                self.client(detail(**{field: value})).detail(self.transport, ARTICLE)
        for body in ("", "<script>ignored</script>"):
            with self.assertRaises(TikHubTransportError):
                self.client(detail(html=body)).detail(self.transport, ARTICLE)

    def test_provider_error_is_redacted_and_blocks_further_requests(self):
        client = self.client({"code": 10002, "message": "alternate-fixture " + URL})
        for _ in range(2):
            with self.assertRaises(TikHubTransportError) as failure:
                client.page(self.transport, USER)
            self.assertNotIn("alternate-fixture", str(failure.exception))
            self.assertNotIn(URL, str(failure.exception))
        self.open.assert_called_once()

    def test_expired_deadline_does_not_send_request(self):
        client = self.client()
        self.transport.deadline = 10
        with self.assertRaises(TikHubTransportError):
            client.detail(self.transport, ARTICLE)
        self.open.assert_not_called()


@patch("intelligence_sources.dajiala.time.sleep", lambda _: None)
class ArchiveRoutingTests(unittest.TestCase):
    def setUp(self):
        from intelligence_sources.tikhub_backfill import TikHubTransport
        self.primary = Mock()
        self.transport = TikHubTransport(
            "synthetic-primary-credential-012345", opener=self.primary, sleeper=lambda _: None,
        )
        self.backup = Mock()
        self.transport.alternate = Dajiala(CONFIG, "alternate-fixture", opener=self.backup)

    def discover(self, offset=""):
        from intelligence_sources.tikhub_backfill import fetch_page
        return fetch_page(self.transport, username=USER, page_size=10, offset=offset)

    def test_no_paid_request_for_empty_primary_page_or_native_recovery(self):
        from intelligence_sources.tikhub_backfill import fetch_detail, TikHubHTTPError
        self.primary.side_effect = [
            response({"code": 200, "data": {"biz_username": USER, "articles": [], "is_end": True}}),
            TikHubHTTPError(400),
            response({"code": 200, "data": {"content": {"content_text": "Native text"}}}),
        ]
        self.assertEqual(self.discover(), ([], "", True))
        self.assertEqual(fetch_detail(self.transport, ARTICLE)["data"]["content"]["content_text"], "Native text")
        self.backup.assert_not_called()

    def test_profile_outage_reuses_first_history_page_and_isolates_cursor(self):
        from intelligence_sources.tikhub_backfill import verify_profile, TikHubHTTPError
        self.primary.side_effect = TikHubHTTPError(400)
        self.backup.side_effect = [response(page()), response(page(is_end=1, offset=""))]
        verify_profile(self.transport, USER, "Fixture")
        rows, cursor, end = self.discover()
        self.assertEqual(len(rows), 1)
        self.assertFalse(end)
        self.assertNotEqual(cursor, "cursor")
        self.assertTrue(self.discover(cursor)[2])
        self.assertEqual(self.primary.call_count, 3)
        self.assertEqual(self.backup.call_count, 2)
        self.assertEqual(json.loads(self.backup.call_args.args[0].data)["offset"], "cursor")

    def test_list_and_detail_recover_only_after_primary_retries(self):
        from intelligence_sources.tikhub_backfill import fetch_detail, TikHubHTTPError
        self.primary.side_effect = TikHubHTTPError(503)
        self.backup.side_effect = [response(page()), response(detail())]
        candidate = self.discover()[0][0]
        self.assertEqual(self.primary.call_count, 3)
        self.assertEqual(fetch_detail(self.transport, candidate)["provider"], "dajiala")
        self.assertEqual(self.primary.call_count, 7)
        self.assertEqual(self.backup.call_count, 2)

    def test_no_cross_provider_cursor_or_bypass_of_identity_check(self):
        from intelligence_sources.tikhub_backfill import TikHubHTTPError
        self.primary.side_effect = TikHubHTTPError(400)
        with self.assertRaises(TikHubHTTPError):
            self.discover("primary-position")
        self.primary.side_effect = [response({"code": 200, "data": {"biz_username": "gh_other"}})]
        with self.assertRaises(BackfillError):
            self.discover()
        self.backup.assert_not_called()

    def test_scope_and_credential_lifetime(self):
        import os
        from intelligence_sources.dajiala import primary_archive, current
        from intelligence_sources.tikhub_backfill import TikHubTransport
        config = dict(CONFIG, provider=dict(CONFIG["provider"], collection_method="tikhub"))
        for profile in ("source-a", "source-b-archive", ""):
            with self.subTest(profile=profile), patch.dict(os.environ, {
                "SNAPSHOT_API_PROFILE": profile, "DAJIALA_WECHAT_KEY": "test-only",
            }):
                with primary_archive(config):
                    self.assertNotIn("DAJIALA_WECHAT_KEY", os.environ)
                    instance = TikHubTransport("synthetic-primary-credential-012345")
                    self.assertEqual(instance.alternate is not None, profile == "source-a")
                self.assertIsNone(current.get())

    def test_timeouts_leave_room_for_alternate_before_discovery_deadline(self):
        self.primary.side_effect = TimeoutError
        self.backup.side_effect = [response(page())]
        self.assertEqual(len(self.discover()[0]), 1)
        self.assertLessEqual(sum(c.args[1] for c in self.primary.call_args_list), 45)

    def test_permanent_http_error_does_not_charge_fallback(self):
        from intelligence_sources.tikhub_backfill import TikHubHTTPError, fetch_detail
        self.primary.side_effect = TikHubHTTPError(401)
        with self.assertRaises(TikHubHTTPError):
            self.discover()
        with self.assertRaises(TikHubHTTPError):
            fetch_detail(self.transport, ARTICLE)
        self.backup.assert_not_called()

    def test_all_detail_endpoints_unreachable_only_skips_retries_in_same_run(self):
        from intelligence_sources.tikhub_backfill import fetch_detail
        other_url = URL.replace("mid=123", "mid=456")
        other = BackfillCandidate("Other", other_url, "", STAMP)
        self.transport.alternate.max_details = 2
        self.primary.side_effect = TimeoutError
        self.backup.side_effect = [response(detail()), response(detail(article_url=other_url, title="Other"))]
        for row in (ARTICLE, other):
            self.assertEqual(fetch_detail(self.transport, row)["provider"], "dajiala")
        self.assertEqual(self.primary.call_count, 4)
        self.assertLessEqual(sum(c.args[1] for c in self.primary.call_args_list), 80)
        self.assertFalse(Dajiala(CONFIG, "fixture").detail_offline)

    def test_verification_page_is_never_used_as_article_body(self):
        for markup in (
            "<html><head><title>Verify</title></head><body>Verify to proceed</body></html>",
            "<html><body>Verification required</body></html>",
            '<div class="weui-msg"><p>Access denied</p></div>',
        ):
            with self.subTest(markup=markup), self.assertRaises(TikHubTransportError):
                self.backup.side_effect = [response(detail(html=markup))]
                Dajiala(CONFIG, "fixture", opener=self.backup).detail(self.transport, ARTICLE)
