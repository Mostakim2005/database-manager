#!/usr/bin/env python3
"""Unit & HTTP integration tests for BD/USD Steam Deal Radar, profiles, friend tagging, and Telegram digest."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import server
from scrapers import steam_deal_radar as radar


class TestDealRadarRulesAndPrivacy(unittest.TestCase):
    def test_profile_evaluation_distinguishes_dead_br_review_bomb_coop_and_sp(self) -> None:
        cfg = radar.load_deal_config()
        res = radar.run_deal_radar(offline=True, notify_telegram=True)
        titles = {d["title"]: d for d in res["deals"]}

        self.assertNotIn("Dead Battle Royale", titles)
        self.assertNotIn("Review Bombed Co-op", titles)
        self.assertIn("Scam With Your Friends", titles)
        self.assertIn("The Witcher 3: Wild Hunt", titles)

        scam = titles["Scam With Your Friends"]
        self.assertIn("coop_friends_party", scam["matched_profiles"])
        self.assertIn("new_rising_indie", scam["matched_profiles"])
        self.assertEqual(scam["owned_by"], ["Alex"])
        self.assertFalse(scam["friend_owned_solo"])

        w3 = titles["The Witcher 3: Wild Hunt"]
        self.assertIn("open_world_sandbox_rpg", w3["matched_profiles"])
        self.assertEqual(w3["owned_by"], ["Alex"])
        self.assertTrue(w3["friend_owned_solo"])

        # Wishlist bypasses discovery gates when price/discount pass
        dead_br = radar._offline_fixtures()[1][990001]
        ok_wl, profs, _ = radar.evaluate_deal_against_config(dead_br, cfg, is_wishlisted=True)
        self.assertTrue(ok_wl)
        self.assertEqual(profs, ["wishlist"])

    def test_public_snapshot_strips_personal_and_friend_fields(self) -> None:
        res = radar.run_deal_radar(offline=True)
        sanitized = radar.build_public_snapshot(res["deals"])
        self.assertGreaterEqual(len(sanitized), 1)
        for row in sanitized:
            self.assertNotIn("owned_by", row)
            self.assertNotIn("friend_owned_solo", row)
            self.assertNotIn("is_wishlisted", row)

    def test_telegram_chunking_and_config_validation(self) -> None:
        res = radar.run_deal_radar(offline=True)
        chunks = radar.format_telegram_digest(res["deals"], max_chars=240)
        self.assertGreaterEqual(len(chunks), 2)
        for ch in chunks:
            self.assertLessEqual(len(ch), 240)

        with self.assertRaises(ValueError):
            radar.validate_deal_config({"globals": {"country": "BAD"}, "profiles": []})

    def test_sqlite_appdetails_cache_hit_and_dedup_cooldown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            conn = radar._ensure_cache_db(tmp_dir / "cache.sqlite")
            try:
                radar.put_cached_appdetails(conn, 12345, {"name": "Cached Game", "type": "game"})
                hit = radar.get_cached_appdetails(conn, 12345, ttl_days=14)
                self.assertEqual((hit or {}).get("name"), "Cached Game")
            finally:
                conn.close()

            seen_p = tmp_dir / "seen.json"
            unseen1, updated1 = radar.filter_unseen_deals([{"appid": 12345, "discount_pct": 60}], seen_path=seen_p)
            self.assertEqual(len(unseen1), 1)
            seen_p.write_text(json.dumps(updated1), encoding="utf-8")
            unseen2, _ = radar.filter_unseen_deals([{"appid": 12345, "discount_pct": 60}], seen_path=seen_p)
            self.assertEqual(len(unseen2), 0)


class TestDealRadarHttpEndpoints(unittest.TestCase):
    def test_deals_and_profiles_endpoints_and_csrf(self) -> None:
        httpd = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.DatabaseHandler)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            base = f"http://127.0.0.1:{port}"
            with urllib.request.urlopen(f"{base}/api/games/deals", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertIn("deals", data)

            with urllib.request.urlopen(f"{base}/api/games/deal-profiles", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                cfg = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(len(cfg["profiles"]), 8)

            # Invalid profile payload returns 400 from loopback Origin
            bad_req = urllib.request.Request(
                f"{base}/api/games/deal-profiles",
                data=json.dumps({"globals": {}, "profiles": []}).encode("utf-8"),
                headers={"Origin": base, "Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx400:
                urllib.request.urlopen(bad_req, timeout=5)
            self.assertEqual(ctx400.exception.code, 400)

            # Non-loopback Origin rejected with 403
            csrf_req = urllib.request.Request(
                f"{base}/api/games/deals/refresh",
                data=b"{}",
                headers={"Origin": "https://evil.example.com", "Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx403:
                urllib.request.urlopen(csrf_req, timeout=5)
            self.assertEqual(ctx403.exception.code, 403)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
