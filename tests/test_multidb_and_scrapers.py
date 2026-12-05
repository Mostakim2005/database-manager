#!/usr/bin/env python3
"""Unit & integration tests for separated domain SQLite hub, verifier, scaffold CLI, and scrapers."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "src"))

import db_export  # noqa: E402
import db_hub  # noqa: E402
import db_verify  # noqa: E402
import server  # noqa: E402
from scrapers.adapters import parse_bd_retail_html, parse_facebook_group_posts  # noqa: E402
from scrapers.base import compute_record_diff, detect_installed_tiers  # noqa: E402
from scrapers.bd_hardware import compute_live_price_sync  # noqa: E402
from scrapers.benchmark_ingest import ingest_csv  # noqa: E402
from scrapers.multi_site_ai import sync_multi_site_ai  # noqa: E402
from scrapers.multi_site_components import sync_multi_site_components  # noqa: E402
from scrapers.multi_site_games import sync_multi_site_games  # noqa: E402
from scrapers.test_stack import SAMPLE_BD_HTML, SAMPLE_FB_TEXT, run_offline_self_test  # noqa: E402


class TestMultiDomainHubAndVerify(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        db_export.compile_separated_domains()

    def test_schema_verification_passes_all_domains(self) -> None:
        report = db_verify.verify_all()
        self.assertTrue(report["ok"], f"Schema verification errors: {report}")
        names = {d["domain"] for d in report["domains"]}
        self.assertEqual(names, {"pc", "games", "ai", "media", "book", "phone", "github"})
        reg = db_hub.load_registry()
        self.assertEqual(db_hub.resolve_domain_key("learning", reg), "book")
        self.assertEqual(db_hub.resolve_domain_key("manga", reg), "media")
        self.assertEqual(db_hub.resolve_domain_key("hardware", reg), "pc")

    def test_domain_health_and_cross_domain_views(self) -> None:
        health = db_hub.query_domain_health()
        self.assertEqual(len(health), 7)
        for item in health:
            self.assertTrue(item["compiled"])
            self.assertGreater(item["record_count"], 0)
            self.assertFalse(item["is_stale"])
            self.assertEqual(len(item["content_sha256"]), 64)
            self.assertTrue(item.get("display_name"))
            self.assertTrue(item.get("group"))

        self.assertFalse(hasattr(db_hub, "query_ai_vram_fit"))

        g_res = db_hub.query_games_by_gpu(gpu_id="rx-6600", max_psu_watts=550)
        self.assertTrue(g_res["psu_safe"])
        self.assertGreaterEqual(g_res["total_games"], 51)
        self.assertGreater(g_res["recommended_count"], 0)

        b_res = db_hub.query_game_benchmarks_with_pc(gpu_id="rx-6600")
        self.assertGreater(b_res["total_benchmarks"], 0)
        self.assertIn("avg_fps", b_res["benchmarks"][0])
        self.assertIn("gpu_name", b_res["benchmarks"][0])

        combos_res = db_hub.query_cpu_gpu_combos(cpu_id="ryzen-5-5600gt")
        self.assertGreater(combos_res["total_combos"], 0)
        self.assertIn("cpu_id", combos_res["combos"][0])
        self.assertIn("gpu_id", combos_res["combos"][0])

    def test_init_domain_scaffold_in_temp_dir(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            data_root = Path(td)
            created = db_export.init_domain_scaffold("Budget Laptops", data_root=data_root)
            self.assertTrue((created / "budget_laptops.json").exists())
            self.assertTrue((created / "schema.json").exists())
            reg = json.loads((data_root / "registry.json").read_text(encoding="utf-8"))
            self.assertIn("budget_laptops", reg["domains"])
            self.assertEqual(reg["domains"]["budget_laptops"]["display_name"], "Budget Laptops")

    def test_cross_domain_http_endpoints(self) -> None:
        httpd = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.DatabaseHandler)
        port = httpd.server_address[1]
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{port}"
            with urllib.request.urlopen(f"{base}/api/domains", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(len(data["health"]), 7)
            with urllib.request.urlopen(f"{base}/api/cross/games-by-gpu?gpu=rx-6600&psu=550", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["psu_safe"])
                self.assertGreaterEqual(data["total_games"], 51)
            with urllib.request.urlopen(f"{base}/api/cross/game-benchmarks?gpu=rx-6600", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertGreater(data["total_benchmarks"], 0)
            with urllib.request.urlopen(f"{base}/api/cross/cpu-gpu-combos?cpu=ryzen-5-5600gt", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertGreater(data["total_combos"], 0)
            with urllib.request.urlopen(f"{base}/api/cross/check-build", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["compatible"])
                self.assertEqual(data["error_count"], 0)
            with urllib.request.urlopen(f"{base}/api/cross/games-storage", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(data["total_games"], 150)
                self.assertGreater(len(data["pc_storage_options"]), 5)
            with urllib.request.urlopen(f"{base}/api/ai/classified?chinese_oss=true", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertGreater(data["total"], 0)
                self.assertIn("chinese_oss", data["bucket_counts"])
            with urllib.request.urlopen(f"{base}/api/ai/variants?models=hydrogen", timeout=5) as resp:
                vdata = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(vdata["count"], 4)
                self.assertIn("variants", vdata)
            with urllib.request.urlopen(f"{base}/ai/viewers/model_explorer_shell.html", timeout=5) as resp:
                self.assertIn("charset=utf-8", (resp.headers.get("Content-Type") or "").lower())
                shell_html = resp.read().decode("utf-8")
                self.assertIn("window.__LLM_SHELL_DATA__", shell_html)
            with urllib.request.urlopen(f"{base}/api/ai/refresh/status", timeout=5) as resp:
                st = json.loads(resp.read().decode("utf-8"))
                self.assertIn("running", st)
                self.assertIn("pct", st)
            with urllib.request.urlopen(f"{base}/ai/index.html", timeout=5) as resp:
                self.assertIn("charset=utf-8", (resp.headers.get("Content-Type") or "").lower())
                ai_html = resp.read().decode("utf-8")
                self.assertIn("aiScatterLabelsPlugin", ai_html)
                self.assertNotIn("ðŸ", ai_html)
                self.assertNotIn("â€”", ai_html)
            with urllib.request.urlopen(f"{base}/api/games/classified", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(data["total"], 51)
                self.assertGreater(len(data["discovery_seeds"]), 0)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_ai_explorer_prefs_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            prefs_file = Path(tmpdir) / "llm-explorer-prefs.json"
            prev_env = os.environ.get("LLM_EXPLORER_PREFS_PATH")
            os.environ["LLM_EXPLORER_PREFS_PATH"] = str(prefs_file)
            httpd = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.DatabaseHandler)
            port = httpd.server_address[1]
            t = threading.Thread(target=httpd.serve_forever, daemon=True)
            t.start()
            base = f"http://127.0.0.1:{port}"
            try:
                with urllib.request.urlopen(f"{base}/api/ai/prefs", timeout=5) as resp:
                    self.assertEqual(json.loads(resp.read().decode("utf-8")), {})
                payload = json.dumps({
                    "hiddenItems": ["m:openai/gpt-6-luna", "v:anthropic/claude-sonnet-5.5:low"],
                    "hiddenCols": ["provider", "family"],
                    "theme": "light",
                    "colorBy": "provider",
                }).encode("utf-8")
                req = urllib.request.Request(
                    f"{base}/api/ai/prefs",
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    res = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(res["ok"])
                    self.assertEqual(res["prefs"]["theme"], "light")
                    self.assertIn("m:openai/gpt-6-luna", res["prefs"]["hiddenItems"])
                with urllib.request.urlopen(f"{base}/api/ai/prefs", timeout=5) as resp:
                    loaded = json.loads(resp.read().decode("utf-8"))
                    self.assertEqual(loaded["colorBy"], "provider")
                    self.assertEqual(loaded["hiddenCols"], ["provider", "family"])
            finally:
                httpd.shutdown()
                httpd.server_close()
                if prev_env is None:
                    os.environ.pop("LLM_EXPLORER_PREFS_PATH", None)
                else:
                    os.environ["LLM_EXPLORER_PREFS_PATH"] = prev_env


class TestScrapersAndDryRunDiff(unittest.TestCase):
    def test_bd_retail_and_fb_parsers(self) -> None:
        bd = parse_bd_retail_html(SAMPLE_BD_HTML, source_name="Star Tech")
        self.assertEqual(len(bd), 2)
        self.assertEqual(bd[0]["price_bdt"], 28500)

        fb = parse_facebook_group_posts(SAMPLE_FB_TEXT)
        self.assertEqual(len(fb), 2)
        self.assertEqual(fb[0]["gpu_model"], "RX 6600")
        self.assertEqual(fb[0]["price_bdt"], 21500)
        self.assertEqual(fb[1]["gpu_model"], "GTX 1660 SUPER")
        self.assertEqual(fb[1]["price_bdt"], 14500)

    def test_dry_run_diff_and_tier_probe(self) -> None:
        diff = compute_record_diff(
            existing=[{"id": "a", "v": 1}, {"id": "b", "v": 2}],
            incoming=[{"id": "a", "v": 1}, {"id": "b", "v": 3}, {"id": "c", "v": 4}],
        )
        self.assertEqual(diff["unchanged_count"], 1)
        self.assertEqual(diff["changed_count"], 1)
        self.assertEqual(diff["added_count"], 1)
        self.assertEqual(diff["removed_count"], 0)

        tiers = detect_installed_tiers()
        self.assertTrue(tiers["tier0_stdlib"]["available"])
        offline = run_offline_self_test()
        self.assertEqual(offline["bd_retail_parsed"], 2)
        self.assertEqual(offline["fb_posts_parsed"], 2)

    def test_bd_hardware_offline_diff_and_benchmark_ingest(self) -> None:
        catalog, diff_table = compute_live_price_sync(offline=True)
        self.assertGreater(len(diff_table), 0)
        self.assertIn("rx-6600", [row["id"] for row in diff_table])

        ingested = ingest_csv()
        self.assertGreaterEqual(ingested, 40)


class TestMultiSiteCatalogExpansion(unittest.TestCase):
    def test_multi_retailer_components_reconciliation(self) -> None:
        catalog, diff_table = sync_multi_site_components(offline=True)
        comps = [item for k, v in catalog.items() if isinstance(v, list) for item in v]
        self.assertGreaterEqual(len(comps), 55)
        # Check categories
        categories = {k for k, v in catalog.items() if isinstance(v, list)}
        expected_cats = {
            "cpus", "gpus", "motherboards", "ram", "ssds", "hdds",
            "monitors", "tvs", "keyboards", "mice", "graphics_tablets"
        }
        self.assertTrue(expected_cats.issubset(categories))

        # Check reconciliation fields
        for c in comps:
            self.assertIn("id", c)
            self.assertIn("price_bdt", c)
            self.assertIn("sources", c)
            self.assertIsInstance(c["sources"], list)
            if c.get("retailer_prices"):
                min_p = min(c["retailer_prices"].values())
                self.assertEqual(c["price_bdt"], min_p)
                self.assertEqual(c["best_retailer"], min(c["retailer_prices"], key=c["retailer_prices"].get))

    def test_multi_site_games_expansion(self) -> None:
        games, stats = sync_multi_site_games(offline=True)
        self.assertGreaterEqual(stats["total"], 150)
        seen_ids = set()
        seen_names = set()
        owned = 0
        wishlist = 0
        for g in games:
            self.assertIn("id", g)
            self.assertIn("name", g)
            self.assertIn("genre", g)
            self.assertIn("ownership", g)
            self.assertIn("priceModel", g)
            self.assertIn("hddSp", g)
            self.assertIn("storageAdvice", g)
            self.assertGreater(g["installGB"], 0)
            self.assertNotIn(g["id"], seen_ids)
            self.assertNotIn(g["name"], seen_names)
            seen_ids.add(g["id"])
            seen_names.add(g["name"])
            if g["ownership"] == "owned":
                owned += 1
            else:
                wishlist += 1
        self.assertGreaterEqual(owned, 105)
        self.assertGreaterEqual(wishlist, 48)

    def test_cross_domain_benchmarks_and_storage_summary(self) -> None:
        b_res = db_hub.query_game_benchmarks_with_pc()
        self.assertGreater(b_res["total_benchmarks"], 40)
        for row in b_res["benchmarks"]:
            self.assertIsNotNone(row["genre"], f"Unjoined benchmark game_id: {row['game_id']}")

        s_res = db_hub.query_games_storage_summary()
        self.assertGreaterEqual(s_res["total_games"], 150)
        self.assertGreater(s_res["owned_install_gb"], 2000.0)
        self.assertGreater(len(s_res["pc_storage_options"]), 5)

    def test_wishlist_unread_tags_on_game_adaptations(self) -> None:
        books = json.loads((ROOT_DIR / "data" / "book" / "books.json").read_text(encoding="utf-8"))["books"]
        witcher_books = [b for b in books if "witcher" in b["title"].lower() or "metro 2033" in b["title"].lower()]
        self.assertGreaterEqual(len(witcher_books), 3)
        for b in witcher_books:
            self.assertEqual(b["ownership_status"], "wishlist")
            self.assertEqual(b["reading_status"], "queued")

        media = json.loads((ROOT_DIR / "data" / "media" / "media_catalog.json").read_text(encoding="utf-8"))
        wl_items = [m for m in media if m.get("watchlist_status")]
        self.assertGreaterEqual(len(wl_items), 6)
        for m in wl_items:
            self.assertIn(m["watchlist_status"], ("plan_to_watch", "plan_to_read"))

    def test_multi_source_ai_reconciliation(self) -> None:
        from scrapers.multi_site_ai import LEGACY_DROPPED_IDS, parse_aa_leaderboard

        data, stats = sync_multi_site_ai(offline=True)
        self.assertGreaterEqual(stats["total"], 45)
        self.assertEqual(stats.get("removed_legacy", 0), 0)
        models = data.get("models", [])
        providers = {m["provider"] for m in models}
        self.assertIn("DeepSeek", providers)
        self.assertIn("Alibaba", providers)
        self.assertIn("Meta", providers)
        self.assertFalse((ROOT_DIR / "web" / "ai" / "model_matrix").exists())
        for m in models:
            self.assertIn("id", m)
            self.assertNotIn(m["id"], LEGACY_DROPPED_IDS)
            self.assertIn("scores", m)
            if "fact_check" in m and isinstance(m["fact_check"], dict):
                self.assertIn("capabilities", m["fact_check"])
                self.assertIn("sources", m["fact_check"])

        from scrapers import multi_site_ai

        sample_aa = '<table><tbody><tr><td><a href="/models/gpt-6-2-astra">GPT-6.2 Astra</a></td><td>62</td><td>$4.00</td><td>14.2</td><td>161.42</td><td>1M</td></tr></tbody></table>'
        orig_sel = multi_site_ai.HAVE_SELECTOLAX
        try:
            for flag in (orig_sel, False):
                multi_site_ai.HAVE_SELECTOLAX = flag
                parsed_aa = parse_aa_leaderboard(sample_aa)
                self.assertIn("gpt-6-2-astra", parsed_aa)
                self.assertEqual(parsed_aa["gpt-6-2-astra"]["intelligence_index"], 62.0)
        finally:
            multi_site_ai.HAVE_SELECTOLAX = orig_sel

    def test_aa_rsc_effort_variants_and_explorer_shell(self) -> None:
        import ai_explorer
        import sqlite3
        import tempfile
        from scrapers.multi_site_ai import parse_aa_leaderboard, parse_aa_rsc_variants

        rsc_payload = json.dumps([
            {
                "id": "v-low",
                "release": {"slug": "gemini-4-hydrogen", "name": "Gemini 4 Hydrogen"},
                "name": "Gemini 4 Hydrogen (Low)",
                "shortName": "Gemini 4 Hydrogen (low)",
                "suffix": "Low",
                "isReasoning": True,
                "isOpenWeights": False,
                "intelligenceIndex": 26.89,
                "intelligenceIndexCostPerTask": 0.367,
                "intelligenceIndexTimePerTask": 94.5,
                "price1mInputTokens": 1.5,
                "price1mOutputTokens": 7.5,
                "cacheHitPrice": 0.075,
                "cacheWritePrice": 0.0833,
                "outputSpeed": 148.8,
                "timeToFirstAnswerToken": 7.3,
                "contextWindowTokens": 1000000,
            },
            {
                "id": "v-xhigh",
                "release": {"slug": "gemini-4-hydrogen", "name": "Gemini 4 Hydrogen"},
                "name": "Gemini 4 Hydrogen (Xhigh)",
                "shortName": "Gemini 4 Hydrogen (xhigh)",
                "suffix": "Xhigh",
                "isReasoning": True,
                "isOpenWeights": False,
                "intelligenceIndex": 54.07,
                "intelligenceIndexCostPerTask": 3.16,
                "intelligenceIndexTimePerTask": 934.6,
                "price1mInputTokens": 1.5,
                "price1mOutputTokens": 7.5,
                "cacheHitPrice": 0.075,
                "cacheWritePrice": 0.0833,
                "outputSpeed": 165.2,
                "timeToFirstAnswerToken": 56.3,
                "contextWindowTokens": 1000000,
            },
        ])
        escaped = json.dumps(rsc_payload)
        fake_html = f"<script>self.__next_f.push([1,{escaped}])</script>"
        variants_map = parse_aa_rsc_variants(fake_html)
        self.assertIn("gemini-4-hydrogen", variants_map)
        self.assertEqual([v["effort"] for v in variants_map["gemini-4-hydrogen"]], ["low", "xhigh"])
        self.assertEqual(variants_map["gemini-4-hydrogen"][0]["time_per_task_s"], 94.5)
        self.assertEqual(variants_map["gemini-4-hydrogen"][1]["cache_write_1m"], 0.0833)

        lb = parse_aa_leaderboard(fake_html)
        self.assertEqual(len(lb["gemini-4-hydrogen"]["variants"]), 2)

        # Verify flattened explorer metrics + standalone shell injection
        cat = ai_explorer.load_catalog()
        flat = ai_explorer.flatten_variants(cat["models"])
        self.assertGreaterEqual(len(flat), 90)
        sub = ai_explorer.filter_variants(flat, models_query=["gemini-4-hydrogen", "claude-sonnet-5.5"])
        base = ai_explorer.resolve_base_variant(flat, "gemini-4-hydrogen:medium")
        enriched = ai_explorer.enrich_comparisons(sub, base)
        self.assertTrue(any(v["pareto_optimal"] for v in enriched))
        self.assertTrue(any(v["effort"] == "xhigh" and v["cost_pct"] is not None for v in enriched))

        with tempfile.TemporaryDirectory() as td:
            out_html = Path(td) / "explorer.html"
            ai_explorer.render_standalone_html({"base_key": base["key"], "variants": enriched}, out_html)
            rendered = out_html.read_text(encoding="utf-8")
            self.assertIn("window.__LLM_SHELL_DATA__", rendered)
            self.assertIn("gemini-4-hydrogen:medium", rendered)
            self.assertNotIn("../vendor/chart.umd.min.js", rendered)

        conn = sqlite3.connect(db_export.DATA_DIR / "ai" / "ai.sqlite")
        try:
            var_cnt = conn.execute("SELECT COUNT(*) FROM ai_model_variants").fetchone()[0]
            self.assertGreaterEqual(var_cnt, 90)
        finally:
            conn.close()

    def test_all_seven_domains_record_counts(self) -> None:
        health = db_hub.query_domain_health()
        counts = {h["domain"]: h["record_count"] for h in health}
        self.assertGreaterEqual(counts.get("pc", 0), 70)
        self.assertGreaterEqual(counts.get("games", 0), 51)
        self.assertGreaterEqual(counts.get("ai", 0), 45)
        self.assertGreaterEqual(counts.get("media", 0), 104)
        self.assertGreaterEqual(counts.get("book", 0), 4)
        self.assertGreaterEqual(counts.get("phone", 0), 4)
        self.assertGreaterEqual(counts.get("github", 0), 35)


class TestMediaDomainIntegration(unittest.TestCase):
    def test_media_doctor_classifier_and_offline_links(self) -> None:
        import media
        from media import adaptation_refresh, link_health
        import catalog_classifier

        self.assertFalse((ROOT_DIR / "src" / "media" / "sync_vault.py").exists())
        catalog = media.load_catalog()
        self.assertGreaterEqual(len(catalog), 110)

        doc = adaptation_refresh.inspect_catalog_doctor(catalog)
        self.assertTrue(doc["healthy"], f"Media doctor reported issues: {doc}")
        self.assertGreater(doc["direct_comix_links"], 80)

        links_report = link_health.audit_catalog_links_offline()
        self.assertTrue(links_report["healthy"])
        self.assertGreater(links_report["total_links"], 100)
        self.assertIn("comix.to", links_report["top_hosts"])

        cls_report = catalog_classifier.classify_media_catalog()
        self.assertEqual(cls_report["total"], len(catalog))
        self.assertIn("manhua", cls_report["origin_counts"])
        self.assertIn("tv_series", cls_report["media_type_counts"])
        self.assertIn("light_novel", cls_report["media_type_counts"])

    def test_media_sitemap_proposals_and_interconnected_franchises(self) -> None:
        import media
        from media import adaptation_refresh

        catalog = media.load_catalog()
        outlander = [m for m in catalog if "outlander" in m.get("name", "").lower()]
        self.assertGreaterEqual(len(outlander), 1)
        self.assertEqual(outlander[0]["media_type"], "tv_series")
        joy_items = [m for m in catalog if m.get("franchise_id") == "joy-of-life"]
        self.assertGreaterEqual(len(joy_items), 3)

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            sitemaps_dir = td_path / "sitemaps"
            sitemaps_dir.mkdir()
            (sitemaps_dir / "list-1.xml").write_text(
                "<urlset><url><loc>https://comix.to/title/abc1-rebirth-of-the-ultimate-master</loc></url></urlset>",
                encoding="utf-8",
            )
            fake_catalog = [
                {
                    "id": "rebirth-ultimate-master",
                    "name": "Rebirth of the Ultimate Master",
                    "alt": "The Ultimate of All Ages",
                    "media_type": "comic",
                    "link": "https://comix.to/browse?q=Rebirth&sort=relevance%3Adesc",
                    "origin": "Chinese Manhua",
                    "anime": "**None**",
                    "live_action": "**None**",
                }
            ]
            proposals = adaptation_refresh.propose_link_upgrades(fake_catalog, sitemaps_dir=sitemaps_dir)
            self.assertEqual(len(proposals), 1)
            self.assertEqual(proposals[0]["proposed_link"], "https://comix.to/title/abc1-rebirth-of-the-ultimate-master")

    def test_media_http_endpoints_and_fetch_helper(self) -> None:
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from media import fetch_helper

        class ProbeHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/missing":
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"<html><body>Joy of Life probe</body></html>")

            def log_message(self, *args):
                pass

        probe_srv = HTTPServer(("127.0.0.1", 0), ProbeHandler)
        probe_port = probe_srv.server_address[1]
        probe_thread = threading.Thread(target=probe_srv.serve_forever, daemon=True)
        probe_thread.start()

        api_srv = server.ReusableThreadingHTTPServer(("127.0.0.1", 0), server.DatabaseHandler)
        api_port = api_srv.server_address[1]
        api_thread = threading.Thread(target=api_srv.serve_forever, daemon=True)
        api_thread.start()

        orig_cf = fetch_helper.HAVE_CURL_CFFI
        try:
            fetch_helper.HAVE_CURL_CFFI = False
            ok_res = fetch_helper.probe_url_status(f"http://127.0.0.1:{probe_port}/ok", delay_sec=0)
            self.assertTrue(ok_res["ok"])
            self.assertEqual(ok_res["state"], "ok")

            bad_res = fetch_helper.probe_url_status(f"http://127.0.0.1:{probe_port}/missing", delay_sec=0)
            self.assertFalse(bad_res["ok"])
            self.assertEqual(bad_res["state"], "broken")

            base = f"http://127.0.0.1:{api_port}"
            with urllib.request.urlopen(f"{base}/api/media?q=Joy%20of%20Life", timeout=5) as resp:
                items = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(len(items), 3)
            with urllib.request.urlopen(f"{base}/api/media?media_type=tv_series", timeout=5) as resp:
                series = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(len(series), 2)
            with urllib.request.urlopen(f"{base}/api/media/doctor", timeout=5) as resp:
                doc = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(doc["doctor"]["healthy"])
            with urllib.request.urlopen(f"{base}/api/media/links", timeout=5) as resp:
                lnk = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(lnk["healthy"])
            with urllib.request.urlopen(f"{base}/api/media/classified", timeout=5) as resp:
                cls = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(cls["total"], 110)
            with urllib.request.urlopen(f"{base}/api/media/refresh/status", timeout=5) as resp:
                rst = json.loads(resp.read().decode("utf-8"))
                self.assertIn("running", rst)
            with urllib.request.urlopen(f"{base}/media/index.html", timeout=5) as resp:
                self.assertIn("no-store", str(resp.headers.get("Cache-Control", "")))
        finally:
            fetch_helper.HAVE_CURL_CFFI = orig_cf
            probe_srv.shutdown()
            probe_srv.server_close()
            api_srv.shutdown()
            api_srv.server_close()

    def test_media_multi_tier_nsfw_and_local_poster_cache(self) -> None:
        import media
        from media import adaptation_refresh, franchise_builder, poster_cache

        catalog = media.load_catalog()
        self.assertGreaterEqual(len(catalog), 300)
        # Ensure zero private mega.nz links leaked and 11 Obsidian franchises were deduplicated
        self.assertFalse(any("mega.nz" in json.dumps(item).lower() for item in catalog))
        btth = [item for item in catalog if item.get("franchise_id") == "battle-through-the-heavens"]
        self.assertGreaterEqual(len(btth), 4)
        self.assertTrue(any(item.get("media_type") == "light_novel" for item in btth))
        self.assertTrue(any(item.get("media_type") == "donghua" for item in btth))
        self.assertTrue(any(item.get("media_type") == "movie" for item in btth))
        self.assertTrue(any(item.get("media_type") == "tv_series" for item in btth))

        secret = [item for item in catalog if item.get("franchise_id") == "secret-class"]
        self.assertEqual(len(secret), 1)
        self.assertTrue(secret[0].get("nsfw"))
        self.assertTrue(all(item.get("added_at") for item in catalog))
        self.assertTrue(any(item.get("release_year") == 2026 for item in btth))

        # Test temporary status persistence & local poster cache isolation
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            tmp_cat = td_path / "media_catalog.json"
            tmp_cat.write_text(json.dumps(btth[:2]), encoding="utf-8")
            res = adaptation_refresh.update_media_entry_status(btth[0]["id"], "reading", catalog_path=tmp_cat)
            self.assertEqual(res["watchlist_status"], "reading")
            reloaded = json.loads(tmp_cat.read_text(encoding="utf-8"))
            self.assertEqual(reloaded[0]["watchlist_status"], "reading")

            cache_dir = td_path / "poster_cache"
            cache_dir.mkdir()
            jpg_bytes = b"\xff\xd8\xff\xe0" + b"0" * 300
            (cache_dir / "sample-item.jpg").write_bytes(jpg_bytes)
            got = poster_cache.get_cached_poster_bytes("sample-item", cache_dir=cache_dir)
            self.assertIsNotNone(got)
            self.assertEqual(got[1], "image/jpeg")

            # Verify YouTube thumbnail extraction & scoped link audit
            yt_thumb = poster_cache.extract_youtube_thumbnail([{"url": "https://www.youtube.com/watch?v=ZUthzoIEGjs"}])
            self.assertEqual(yt_thumb, "https://i.ytimg.com/vi/ZUthzoIEGjs/hqdefault.jpg")

            # Verify idempotent re-run creates zero duplicates
            expanded_again, stats_again = franchise_builder.build_multi_tier_catalog(catalog, include_obsidian_batch=True)
            self.assertEqual(stats_again["imported_franchises"], 0)
            self.assertEqual(len(expanded_again), len(catalog))

    def test_media_shared_mappings_and_discover_offline(self) -> None:
        from media import mappings

        self.assertGreaterEqual(mappings.compute_title_similarity("Bu Liang Ren", "Buliang Ren"), 0.95)
        with tempfile.TemporaryDirectory() as td:
            mdir = Path(td)
            (mdir / "fribb-anime-list-full.json").write_text(
                json.dumps([{"anilist_id": 195883, "mal_id": 61564, "imdb_id": ["tt9999999"], "themoviedb_id": {"tv": 12345}}]),
                encoding="utf-8",
            )
            (mdir / "anime-offline-database-minified.json").write_text(
                json.dumps(
                    {
                        "data": [
                            {
                                "title": "Shenguo Zhi Shang",
                                "synonyms": ["Over the Divine Realms"],
                                "type": "ONA",
                                "episodes": 17,
                                "status": "FINISHED",
                                "animeSeason": {"year": 2025},
                                "picture": "https://example.com/s1.jpg",
                                "sources": ["https://anilist.co/anime/195883", "https://myanimelist.net/anime/61564"],
                                "relatedAnime": ["https://anilist.co/anime/199088"],
                            },
                            {
                                "title": "Shenguo Zhi Shang 2",
                                "synonyms": ["Over the Divine Realms S2"],
                                "type": "ONA",
                                "episodes": 24,
                                "status": "UPCOMING",
                                "animeSeason": {"year": 2026},
                                "picture": "https://example.com/s2.jpg",
                                "sources": ["https://anilist.co/anime/199088"],
                                "relatedAnime": [],
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            resolved = mappings.resolve_cross_ids(anilist_id=195883, mappings_dir=mdir)
            self.assertTrue(resolved["found"])
            self.assertEqual(resolved["mal_id"], 61564)
            self.assertEqual(resolved["imdb_id"], "tt9999999")
            self.assertEqual(resolved["poster_url"], "https://example.com/s1.jpg")

            fake_catalog = [
                {
                    "id": "over-the-divine-realms-3d-donghua",
                    "name": "Over the Divine Realms",
                    "media_type": "donghua",
                    "franchise_id": "over-the-divine-realms",
                    "franchise_title": "Over the Divine Realms",
                    "link": "https://anilist.co/anime/195883",
                    "links": [{"label": "AniList", "url": "https://anilist.co/anime/195883", "kind": "tracker"}],
                }
            ]
            disc = mappings.discover_new_adaptations(
                fake_catalog,
                franchise_filter="over-the-divine-realms",
                include_live_anilist=False,
                mappings_dir=mdir,
            )
            self.assertEqual(disc["franchises_with_new_candidates"], 1)
            self.assertEqual(disc["proposals"][0]["new_candidates"][0]["anilist_id"], 199088)


if __name__ == "__main__":
    unittest.main()
