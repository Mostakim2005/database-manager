#!/usr/bin/env python3
"""Unit & HTTP integration tests for 15-year Game Awards (2011-2026), port watch, and GPU cross-link."""

from __future__ import annotations

import json
import sqlite3
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import db_export
import db_hub
import db_verify
import server
from scrapers import tga_ingest, tga_port_watch


class TestGameAwardsIngestAndPortWatch(unittest.TestCase):
    def test_wikitext_parsers_and_aggregation_preserve_console_exclusives(self) -> None:
        vga_wt = """
===2011 awards===
{| class="wikitable"
|-
!Award
!Winner
!Nominees
|-
|Game of the Year
|''[[The Elder Scrolls V: Skyrim]]''
|*''[[Portal 2]]''
|}
"""
        tga_wt = """
== Winners and nominees ==
{| class=wikitable
|-
! style="background:#eedd82;" | [[The Game Award for Game of the Year|Game of the Year]]
! style="background:#eedd82;" | Best Independent Game
|-
| valign="top" |
* '''''[[Astro Bot]]'' – [[Team Asobi]]'''{{double-dagger}}
** ''[[Balatro]]'' – [[LocalThunk]]
| valign="top" |
* '''''[[Balatro]]'' – [[LocalThunk]]'''{{double-dagger}}
|}
"""
        vga_rows = tga_ingest.parse_spike_vga_wikitext(vga_wt, target_years=(2011,))
        tga_rows = tga_ingest.parse_tga_wikitext(tga_wt, year=2024)
        agg = tga_ingest.aggregate_award_entries(
            vga_rows + tga_rows,
            games_catalog=[{"id": "skyrim", "name": "The Elder Scrolls V: Skyrim", "ownership": "owned", "genre": "rpg", "gpuMinTier": 2.0, "gpuRecTier": 4.0}],
            benchmarked_game_ids={"skyrim"},
        )
        by_title = {r["game_title"]: r for r in agg}
        self.assertEqual(by_title["The Elder Scrolls V: Skyrim"]["goty_status"], "goty_winner")
        self.assertTrue(by_title["The Elder Scrolls V: Skyrim"]["hasBenchmarks"])
        self.assertEqual(by_title["Astro Bot"]["pc_status"], "console_exclusive")
        self.assertEqual(by_title["Astro Bot"]["goty_status"], "goty_winner")
        self.assertEqual(by_title["Balatro"]["wins"], ["Best Independent Game"])
        self.assertEqual(by_title["Balatro"]["nominations"], ["Game of the Year"])

    def test_port_watch_offline_detects_unofficial_port_transition(self) -> None:
        records = [
            {
                "id": "tga-2026-zelda-oot",
                "event": "TGA",
                "year": 2026,
                "game_title": "The Legend of Zelda: Ocarina of Time",
                "pc_status": "console_exclusive",
                "port_notes": "",
                "port_sources": [],
            },
            {
                "id": "tga-2024-astro-bot",
                "event": "TGA",
                "year": 2024,
                "game_title": "Astro Bot",
                "pc_status": "console_exclusive",
                "port_notes": "",
                "port_sources": [],
            },
        ]
        summary = tga_port_watch.scan_console_exclusives(records, limit=10, offline=True)
        self.assertEqual(summary["checked"], 2)
        self.assertEqual(summary["transitions_count"], 1)
        self.assertEqual(records[0]["pc_status"], "unofficial_pc_port")
        self.assertEqual(records[1]["pc_status"], "console_exclusive")


class TestGameAwardsSqliteHubAndHttp(unittest.TestCase):
    def test_awards_schema_verify_and_cross_domain_gpu_query(self) -> None:
        report = db_verify.verify_all(domain_filter="games")
        self.assertTrue(report["ok"], f"games domain verification failed: {report}")
        dom = report["domains"][0]
        self.assertGreaterEqual(dom.get("awards_count", 0), 1000)

        counts = db_export.compile_separated_domains()
        self.assertGreaterEqual(counts["games"], 190)

        games_db = db_export.DATA_DIR / "games" / "games.sqlite"
        conn = sqlite3.connect(games_db)
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            self.assertIn("game_awards", tables)
            cnt = conn.execute("SELECT COUNT(*) FROM game_awards").fetchone()[0]
            self.assertGreaterEqual(cnt, 1000)
        finally:
            conn.close()

        cross = db_hub.query_game_awards_by_gpu(gpu_id="rx-6600", max_psu_watts=550)
        self.assertTrue(cross["psu_safe"])
        self.assertGreaterEqual(cross["total_awards"], 1)

    def test_awards_http_endpoints_and_csrf_guards(self) -> None:
        httpd = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.DatabaseHandler)
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            base = f"http://127.0.0.1:{port}"
            with urllib.request.urlopen(f"{base}/api/games/awards?year=2024&result=winner", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                rows = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(len(rows), 1)
                self.assertTrue(any(r["game_title"] == "Astro Bot" for r in rows))

            with urllib.request.urlopen(f"{base}/api/cross/game-awards-by-gpu?gpu=rx-6600&psu=550", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                cross = json.loads(resp.read().decode("utf-8"))
                self.assertIn("awards", cross)

            # Non-loopback Origin must be rejected on POST actions
            req = urllib.request.Request(
                f"{base}/api/games/awards/check-ports",
                data=b"{}",
                headers={"Origin": "https://evil.example.com", "Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, 403)
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
