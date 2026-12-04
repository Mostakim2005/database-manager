# Project Operating Instructions (`AGENTS.md`)
> **Notice:** This project inherits user profile, confirmation gates, OS-default vs. Shared Libraries/Ecosystem Registry rules, GitHub-first CI/CD defaults, Top-Secret Local-Only rules, closed-loop `AUDITS.md`/`UIUX.md` and `Downloads\` report routing, pre-commit doc sync, and visual/doc standards from master `AGENTS.md`. Do not duplicate those rules here.

## 1. Repository Classification & Tech Stack
* **Project Name:** Database Manager
* **Verification Mode:** `[GitHub-First (Remote Configured)]`
* **Remote Repository:** `https://github.com/Mostakim2005/database-manager`
* **Runtime / Language:** Python 3.10+ — the core (server, export, verify, federation, CLI) is standard library only; optional scraping extras come from `requirements-scrapers.txt`
* **Framework / Host:** `http.server` + vanilla HTML5/CSS3/ES6 safe-DOM dashboards + SQLite 3
* **Target OS / Build Output:** Cross-platform local portal on `http://127.0.0.1:8770`, terminal CLI, and the Windows launchers `start-server.bat` / `run-cli.bat`
* **Shared Libraries & Local Ports:** Portal `8770`; CLIProxyAPI `127.0.0.1:8317` (reached only through the backend proxy); shared media datasets in `%LOCALAPPDATA%\SharedLibraries\media-mappings\`; `media-lookup.exe` installed to `~/.local/bin/`

## 2. Verification & Build Commands (Mirrored in CI)
*(These run in `.github/workflows/ci.yml` on push/PR; `local-ci.ps1` mirrors the same stages for Windows.)*
* **CLI Smoke Test:** `python src/server.py --cli` (or `--cli "claude" --json`)
* **Unit & Regression Tests:** `python -m unittest discover -s tests -v`
* **SQLite Compilation & Verification:** `python src/db_export.py` then `python src/db_export.py --verify` then `python src/db_verify.py` (supports aliases, e.g. `--domain learning`)
* **Domain Scaffold:** `python src/db_export.py --init-domain <name>`
* **Scraper Stack Probe:** `python src/scrapers/test_stack.py` (offline fixtures) and `--live --dry-run` (network probe)
* **BD Retail Sync:** `python src/scrapers/bd_hardware.py --dry-run`
* **Game Benchmark Ingest:** `python src/scrapers/benchmark_ingest.py --verify`
* **Compatibility Engine & Classifiers:** `python src/compatibility_engine.py --demo`, `python src/catalog_classifier.py --games`, `--ai --chinese-oss`, `--media`, `--github`, `python src/ai_explorer.py --pareto`
* **Media Catalog CLI:** `python src/media/cli.py --verify --json`, `--doctor --json`, `--discover-new --offline --limit 3`, `--check-links`
* **GitHub Repo CLI:** `python src/github/cli.py --verify --json`, `--doctor --json`
* **Python Syntax Check:** `python -m py_compile src/server.py src/agent_proxy.py src/ai_explorer.py src/book_sync.py src/db_export.py src/db_hub.py src/db_verify.py src/scrapers/base.py src/scrapers/adapters.py src/scrapers/test_stack.py src/scrapers/bd_hardware.py src/scrapers/benchmark_ingest.py src/scrapers/multi_site_components.py src/scrapers/multi_site_games.py src/scrapers/multi_site_ai.py src/compatibility_engine.py src/catalog_classifier.py src/media/__init__.py src/media/fetch_helper.py src/media/crawler.py src/media/indexer.py src/media/matcher.py src/media/mappings.py src/media/adaptation_refresh.py src/media/link_health.py src/media/poster_cache.py src/media/franchise_builder.py src/media/cli.py src/github/__init__.py src/github/local_sync.py src/github/scanner.py src/github/exporter.py src/github/cli.py`
* **JSON Schema Validation:** `python -c "import json; [json.load(open(p, encoding='utf-8')) for p in ('data/registry.json','data/pc/pc.json','data/games/games.json','data/ai/models_master.json','data/ai/manual_overrides.json','data/media/media_catalog.json','data/book/books.json','data/phone/phones.json','data/github/repos_public.json','data/ai/taxonomy.json','data/games/taxonomy.json')]"`
* **Structure & Doc Parity:** `python tools/doc_parity_check.py` (UTF-8 no-BOM, doc headers, `[TYPE: Slug]` cross-links, live `path :: symbol` anchors, no HTML in `docs/`)
* **Local Verification Runner:** `powershell -NoProfile -ExecutionPolicy Bypass -File .\local-ci.ps1`

## 3. Repository Directory Structure & Conventions
* `data/` — one folder per registered domain (`pc`, `games`, `ai`, `media`, `book`, `phone`, `github`) plus `data/registry.json`, which owns `groups`, `display_name`, `short_label`, `aliases`, and `cross_domain_views`. Compiled `*.sqlite` files and live caches are gitignored; the JSON catalogs are the committed source of truth.
* **Mandatory game benchmark convention:** every new game or benchmark refresh must fill all 8 progressive GPUs in `data/games/taxonomy.json :: benchmark_gpu_ladder` (`vega-7-igpu`, `rx-580-8gb`, `gtx-1660-super`, `rtx-2060-super`, `rx-6600`, `rtx-2070`, `rtx-3060`, `rtx-2070-super`) paired with the `AMD Ryzen 5 5600GT` baseline, or `benchmarks.csv` and the `pc` joins drift apart.
* `web/` — `web/index.html` is the registry-driven portal; each domain has its own safe-DOM dashboard (`web/pc/`, `web/games/`, `web/ai/`, `web/media/`, `web/book/`, `web/phone/`, `web/github/`). `web/shared/nav.js` injects the cross-domain switcher bar on standalone pages.
* `src/` — `server.py` (portal, REST API, CLI search), `db_export.py` (SQLite compilation), `db_hub.py` (ATTACH federation), `db_verify.py` (schema contracts), `compatibility_engine.py`, `catalog_classifier.py`, `agent_proxy.py`, `book_sync.py`, plus the `media/`, `github/`, and `scrapers/` packages.
* `tests/` — `unittest` suites split by concern: `test_database_manager.py` (export, CLI, HTTP), `test_multidb_and_scrapers.py` (domains, federation, scrapers, media), `test_compatibility_and_classifiers.py` (PC rules, taxonomies), `test_github_domain.py` (scanner, triage, CSRF, CLIProxy).
* `tools/` — `media-lookup-cli/` (standalone Go CLI) and `doc_parity_check.py` (the Stage 9 doc/anchor validator).
* `docs/` — the three-doc suite (`PRODUCT.md`, `ARCHITECTURE.md`, `DECISIONS_AND_TRAPS.md`) plus deep dives in `docs/modules/`. Scan dynamically with `grep -n -A 1 "^### \[" docs/` and read only the matched slice.
* `preview/` — on-demand HTML/CSS/JS visual previews only; never place HTML inside `docs/`.
* `.github/workflows/ci.yml` — authoritative verification runner; `local-ci.ps1` — local Windows mirror that writes patch-ready failure reports to `%USERPROFILE%\Downloads\`.

## 4. Critical Trap Pointers (1-Line Warnings Only)
*(Keyed by `[TRAP: <Slug>]`. Full rationale, `Why This Trap Exists`, and `Protected Code Anchors` live in `docs/DECISIONS_AND_TRAPS.md` and `docs/modules/traps-detail.md`.)*
* **`[TRAP: String-Suffix-Context-Window-Parsing]`:** Never call `int()` on context tokens — `'1M'` / `'200k'` suffixes must route through `parse_context_window`.
* **`[TRAP: Selectolax-Lexbor-Deprecation-In-Python-3-13-Plus]`:** Import `selectolax.lexbor.LexborHTMLParser`, never the deprecated Modest `parser.HTMLParser`.
* **`[TRAP: Star-Tech-Price-Span-Concatenation]`:** Read `.price-new` before `.p-item-price`, or sale and regular prices concatenate into a 7-figure number.
* **`[TRAP: SQLite-Dict-Parameter-Binding-Error]`:** `json.dumps()` nested objects before binding; SQLite rejects `dict` parameters.
* **`[TRAP: Motherboard-USB-C-DP-Alt-Mode-Absence]`:** Budget AM4 boards do not route DP-Alt-Mode — drawing pens need 3-in-1 HDMI + USB to the GPU.
* **`[TRAP: SMR-HDD-Gaming-IOWait-Freezes]`:** Never recommend SMR drives for game libraries; they freeze on Steam/Windows background writes.
* **`[TRAP: High-TDP-Transient-Power-Spikes]`:** Never size the 550W PSU from TDP alone — apply the 1.35x / 1.65x / 2.0x transient multipliers.
* **`[TRAP: Effort-Simulation-Key-Mismatch]`:** Normalize `ultra` vs `ultra_high` effort keys or every simulated score becomes `NaN`.
* **`[TRAP: Binary-Redirection-Encoding-In-Powershell]`:** Use `-OutFile` / `WriteAllBytes`; PowerShell `>` corrupts binary downloads.
* **`[TRAP: JavaScript-Booleans-In-Python-Dictionaries]`:** Sanitize pasted JSON `true`/`false`/`null` to `True`/`False`/`None` or `json.loads`.
* **`[TRAP: Multi-Site-Retailer-Price-Spread-SKU-Mismatch]`:** Flag >20% spreads as `spread_alert` for SKU review; never silently pick a winner across cooler tiers.
* **`[TRAP: YouTube-Description-FPS-Regex-Noise]`:** Restrict FPS extraction to benchmark chapter or `avg` / `1% low` lines; `144Hz` is not a frame rate.
* **`[TRAP: Int-Object-Has-No-Attribute-Is-Integer-Python-3-11]`:** Call `.is_integer()` only on floats — CI runs Python 3.11.
* **`[TRAP: Manga-Jikan-And-JS-Rendered-Search-Pages]`:** Jikan times out here and Viki/iQIYI return JS shells — treat empty HTTP 200 as inconclusive.
* **`[TRAP: Obsidian-Manhua-Vault-Outlander-Preservation]`:** Never commit private MEGA links; Obsidian write-back is retired and `Outlander` stays a clean `tv_series` record.
* **`[TRAP: Schema-Json-Range-Bounds-Must-Be-Arrays]`:** Author `ranges` as `[min, max]` arrays; `{min, max}` objects crash `db_verify.py`.
* **`[TRAP: GitHub-Live-Cache-Private-Repo-Leak]`:** Keep `live_cache.json` gitignored and filter `is_private` out of `repos_public.json`.
* **`[TRAP: GitHub-Latest-Run-And-Conclusion-None]`:** Unwrap with `r.get("latest_run") or {}` and handle a `None` conclusion.
* **`[TRAP: Dataview-Fork-Push-Timestamp-Anomaly]`:** Compare HEAD commit date to `pushed_at`; metadata bumps fake activity on dormant forks.
* **`[TRAP: Steam-Storesearch-Sequel-Ranking-And-Bundle-Prices]`:** Match exact titles before `items[0]`, and never read a missing `price_overview` as free-to-play.
* **`[TRAP: Gradient-Heading-Fill-Inheritance-And-HTML-Mojibake]`:** Gradient fills go on a text-only span sibling to badges; keep `; charset=utf-8` on HTML/JS/CSS and write UTF-8 without BOM.
* **`[TRAP: Stale-Server-Process-Masking-New-Async-Endpoints]`:** Restart `server.py` after route edits — static files reload instantly, in-memory handlers do not.
* **`[TRAP: IMDb-Title-WAF-And-MangaUpdates-Ambiguous-NSFW-Similarity]`:** Use IMDb suggestion JSON, not `www.imdb.com/title/`, and gate MangaUpdates NSFW flags behind strict similarity.
* **`[TRAP: Stale-Static-Iframe-Cache-On-Local-HTTPServer]`:** Emit `Cache-Control: no-store` and version iframe `src` URLs with `?v=<server_build>`.
* **`[TRAP: Chart-Canvas-Destruction]`:** Archived Obsidian plugin scope — call `.destroy()` before re-instantiating Chart.js.
* **`[TRAP: Single-Rail-12V-Transient-Overshoot]`:** Archived Obsidian plugin scope — never bypass the 550W single-rail transient ceiling for Zen 3 + high-draw GPUs.
