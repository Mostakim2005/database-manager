# Architectural Decisions, Waivers & Landmines (`DECISIONS_AND_TRAPS.md`)
> Records architectural pivots, intentional waivers, who made each choice, and every engineering landmine never to touch. *(Decision reasoning and pivot maps live in `docs/modules/decisions-history.md`; full trap mechanics and remediation live in `docs/modules/traps-detail.md`; 1-line `[TRAP: <Slug>]` pointers live in root `AGENTS.md`.)*

## 1. Architectural Decisions, Pivots & Audit Waivers
*(Each entry keeps the decision, its linked surface, and who made it. Options considered and the rejected path are written out in `docs/modules/decisions-history.md`.)*

### Unified Multi Domain Manager
Consolidated AI models, PC game compatibility and hardware planning into one `Database Manager` repository instead of three drifting ones.

### Zero Dependency Python Backend
Server and CLI were built on the Python standard library so the app starts instantly with no virtualenv or `pip install`.

### Multi Tier Scraper Stack
Scraping uses a tiered fallback (stdlib, then httpx/selectolax, then Scrapling) with non-destructive diff previews instead of one heavy browser stack.

### Separated Domain SQLite With Federated Hub
Split the monolithic SQLite file into per-domain databases unified by in-memory `ATTACH` and `data/registry.json`.

### Multi Axis Taxonomy Over Single Tag
Model and game metadata is classified on several declarative axes rather than a single flat category string.

### Multi Site Consensus And Spread Alerts
Every price and spec record requires multi-source consensus, with automatic >20% spread alerts before anything is written.

### Manga Manager Consolidation
The standalone Manga Manager was folded in as a SQLite/web domain with cached XML sitemaps kept out of git.

### GitHub Manager Consolidation
The standalone GitHub Manager was folded in as the `github` DevOps domain, resolving the `127.0.0.1:8765` AnkiConnect port collision.

### Domain Reorganization PC Media And VRAM Decoupling
Merged `hardware` + `cpus` + `pc_components` into `pc`, decoupled `ai` from local VRAM entirely, expanded `manga` into `media`, and enforced per-domain table isolation with 404 on retired routes.

### Rename Ready Registry Groups And New Domains
Domain grouping, display names and aliases drive tabs, stats, CLI and routing dynamically, with `book` and `phone` scaffolded on the same footing.

### Unified Steam And RTS Games Schema v4
The RTS wishlist and the personal Steam library were unified under one schema v4.0.0 with a single sets of genres and settings.

### Progressive 8 GPU Benchmark Ladder And CLIProxy Integration
Standardized benchmark collection on an 8-GPU ladder, added local-vs-web git drift tracking in gitignored state, and routed CLIProxyAPI through the backend.

### Live TriSource Strict CurrentGen AI Sync
Replaced frozen inline AI snapshots with a live tri-source pipeline restricted to 48 current-gen models, plus async refresh and readable dense tables.

### Multi Tier Media Franchise Graph And Local Poster Cache
The media domain became a three-tier franchise graph with opt-in 18+ filtering, local poster caching, per-entry status and a Reddit-style tree.

### Steam Deal Radar And 15 Year Game Awards Consolidation
Consolidated the standalone Steam Deal Radar plan and 2011–2026 Game Awards + Console Port Watch directly into `Database Manager`'s `games` domain (`127.0.0.1:8770`, stdlib Python + JSON declarative `deal_profiles.json` + public GitHub Actions daily Telegram digest), avoiding a duplicate repository and sharing the 8-GPU Vega 7 compatibility ladder.

---

## 2. Do-Not-Touch Engineering Landmines (Traps)
*(Each trap is a stop sign: the strict rule plus the code it protects. The hidden mechanism, failure numbers and remediation detail are written out in `docs/modules/traps-detail.md`.)*

### String Suffix Context Window Parsing
Upstream context windows arrive as `'1M'` / `'200k'` strings, so a bare `int()` throws `ValueError`.
* **Strict Rule:** **NEVER** call `int()` on a context-token field; always route it through `parse_context_window()`.
* **Protected Code Anchors:** `src/db_export.py :: parse_context_window`, `src/scrapers/multi_site_ai.py :: _parse_ctx_str`

### Selectolax Lexbor Deprecation In Python 3 13 Plus
`selectolax 1.0+` deprecates the Modest backend, so `selectolax.parser.HTMLParser` warns or fails on newer Python.
* **Strict Rule:** **NEVER** import `selectolax.parser.HTMLParser` directly; import `LexborHTMLParser` with a graceful try/except fallback.
* **Protected Code Anchors:** `src/scrapers/adapters.py :: parse_bd_retail_html`, `src/scrapers/base.py :: fetch_tier1_httpx`

### Star Tech Price Span Concatenation
Star Tech cards hold sale and regular prices in sibling spans, so taking the container text merges them into one absurd number.
* **Strict Rule:** **NEVER** read `.p-item-price` text directly; target `.price-new` first and validate the result against sane GPU price bounds.
* **Protected Code Anchors:** `src/scrapers/bd_hardware.py :: parse_startech_results`

### SQLite Dict Parameter Binding Error
SQLite accepts only scalars, so binding a nested `dict` raises `sqlite3.ProgrammingError`.
* **Strict Rule:** **NEVER** bind a dict or list as a SQLite parameter; serialize with `json.dumps()` or extract scalars first.
* **Protected Code Anchors:** `src/db_export.py :: export_pc_domain`, `src/db_export.py :: export_ai_models`

### Motherboard USB C DP Alt Mode Absence
Budget AM4 boards route USB 3.2 data only, so a single-cable pen display shows No Signal on the Type-C port.
* **Strict Rule:** **NEVER** assume a motherboard Type-C port carries DisplayPort; require 3-in-1 HDMI + USB-A to the GPU instead.
* **Protected Code Anchors:** `src/compatibility_engine.py :: evaluate_build`, `data/pc/pc.json :: motherboards`

### SMR HDD Gaming IOWait Freezes
SMR drives pay a read-modify-write penalty on small writes, freezing games during Steam or Windows background updates.
* **Strict Rule:** **NEVER** recommend SMR drives for a game library; keep games on NVMe or CMR media.
* **Protected Code Anchors:** `src/compatibility_engine.py :: evaluate_build`, `data/pc/pc.json :: hdds`

### High TDP Transient Power Spikes
GPUs at or above 250W pull microsecond bursts up to 2.0x TDP that trip a 550W single-rail OCP even when continuous load looks safe.
* **Strict Rule:** **NEVER** size PSU safety from TDP alone; apply the 1.35x / 1.65x / 2.0x transient multipliers and flag `peak_spike > psu_capacity`.
* **Protected Code Anchors:** `src/compatibility_engine.py :: compute_transient_metrics`, `src/compatibility_engine.py :: _transient_multiplier`

### Effort Simulation Key Mismatch
A `ultra` versus `ultra_high` key mismatch made effort-simulation scores compute as `NaN` across the matrix.
* **Strict Rule:** **NEVER** read an effort multiplier key without normalizing `ultra` and `ultra_high` to the same form.
* **Protected Code Anchors:** `src/scrapers/multi_site_ai.py :: _build_effort_simulation`, `web/ai/index.html :: normalizeEffortKey`

### Binary Redirection Encoding In Powershell
PowerShell `>` redirection applies text encoding and corrupts binary downloads.
* **Strict Rule:** **NEVER** use `>` or `Out-File` for binary payloads; use `Invoke-WebRequest -OutFile` or `WriteAllBytes`.
* **Protected Code Anchors:** `src/update_models.ps1`

### JavaScript Booleans In Python Dictionaries
Pasted JSON fixtures with lowercase `true` / `false` raise `NameError` inside Python source.
* **Strict Rule:** **NEVER** paste raw JSON literals into `.py` files; sanitize to `True` / `False` / `None` or parse with `json.loads`.
* **Protected Code Anchors:** `src/scrapers/multi_site_games.py :: normalize_game_record`, `src/scrapers/multi_site_ai.py :: _reconcile_live_sources`

### Multi Site Retailer Price Spread SKU Mismatch
Comparing retailers by coarse chip name flags cooler-tier differences as a false >20% spread.
* **Strict Rule:** **NEVER** silently resolve a >20% spread; flag `spread_alert` and keep individual retailer prices for human review.
* **Protected Code Anchors:** `src/scrapers/multi_site_components.py :: reconcile_component_prices`, `src/scrapers/bd_hardware.py :: compute_live_price_sync`

### YouTube Description FPS Regex Noise
Loose regex over video descriptions captures memory clock or monitor refresh figures as frame rates.
* **Strict Rule:** **NEVER** extract FPS from a bare number-plus-unit match; require benchmark chapter context or explicit `avg` / `1% low` wording.
* **Protected Code Anchors:** `src/scrapers/benchmark_ingest.py :: parse_ytdlp_metadata`

### Int Object Has No Attribute Is Integer Python 3 11
`int.is_integer()` does not exist on Python 3.10/3.11, which is what CI runs.
* **Strict Rule:** **NEVER** call `.is_integer()` on a value that may be an `int`; guard with `isinstance` or wrap in `float()`.
* **Protected Code Anchors:** `src/scrapers/multi_site_components.py :: _clean_num`, `src/scrapers/multi_site_components.py :: parse_price`

### Manga Jikan And JS Rendered Search Pages
Jikan times out from this host, `comix.to/browse` is SPA/Cloudflare gated, and Viki/iQIYI return 200 shells with no server-rendered results.
* **Strict Rule:** **NEVER** treat an empty HTTP 200 shell as proof a title has no adaptation; probe sitemaps and reachable APIs instead.
* **Protected Code Anchors:** `src/media/crawler.py :: fetch_sitemaps`, `src/media/fetch_helper.py :: safe_get`, `src/media/adaptation_refresh.py :: probe_public_adaptation_sources`

### Obsidian Manhua Vault Outlander Preservation
Obsidian markdown write-back was retired, and private MEGA links from the personal Outlander note must never reach public JSON.
* **Strict Rule:** **NEVER** commit private file-host links, and **NEVER** reintroduce `sync_vault.py` write-back; `Database Manager` JSON/SQLite is canonical.
* **Protected Code Anchors:** `data/media/media_catalog.json`, `src/media/franchise_builder.py :: build_multi_tier_catalog`

### Schema Json Range Bounds Must Be Arrays
`db_verify.py` unpacks range bounds positionally, so `{min, max}` objects iterate over their string keys and crash.
* **Strict Rule:** **NEVER** author `ranges` as objects; every bound is a two-element `[min, max]` array.
* **Protected Code Anchors:** `src/db_verify.py :: verify_domain`

### GitHub Live Cache Private Repo Leak
Live scans capture private repositories, so committing the raw cache would publish private names and commits.
* **Strict Rule:** **NEVER** commit `live_cache.json`, `sync_state.json` or `local_roots.json`, and always filter `is_private` when writing `repos_public.json`.
* **Protected Code Anchors:** `src/github/scanner.py :: write_public_snapshot`, `src/github/scanner.py :: redact_public_repos`

### GitHub Latest Run And Conclusion None
Repos without Actions store `latest_run: None` and in-progress runs store `conclusion: None`, crashing naive chained `.get()` calls.
* **Strict Rule:** **NEVER** chain `.get()` on a possibly-`None` field; unwrap with `r.get("latest_run") or {}` and handle a `None` conclusion explicitly.
* **Protected Code Anchors:** `src/github/exporter.py :: _format_ci_badge`, `src/github/scanner.py :: triage_repositories`

### Dataview Fork Push Timestamp Anomaly
GitHub bumps `pushed_at` on metadata touches, which would file dormant forks like `dataview-fork` under the 0–4 day bucket.
* **Strict Rule:** **NEVER** bucket a repo from `pushed_at` alone; compare the newest commit date and flag a stale push anomaly when they diverge.
* **Protected Code Anchors:** `src/github/scanner.py :: triage_repositories`, `src/github/scanner.py :: _PUSH_COMMIT_ANOMALY_GAP_DAYS`

### Steam Storesearch Sequel Ranking And Bundle Prices
Steam search ranks sequels above exact matches, and delisted or bundled apps omit `price_overview`.
* **Strict Rule:** **NEVER** take `items[0]` blindly and **NEVER** read a missing `price_overview` as free-to-play.
* **Protected Code Anchors:** `src/scrapers/multi_site_games.py :: fetch_steam_metadata`, `src/scrapers/multi_site_games.py :: build_record_from_steam`

### Gradient Heading Fill Inheritance And HTML Mojibake
`-webkit-text-fill-color: transparent` inherits into nested badges and makes them invisible, while PowerShell re-encoding double-encodes UTF-8 into mojibake.
* **Strict Rule:** **NEVER** put badges inside a gradient-filled heading, and **NEVER** drop `; charset=utf-8` or round-trip HTML through PowerShell strings.
* **Protected Code Anchors:** `src/server.py :: DatabaseHandler.guess_type`, `web/ai/index.html :: PROVIDER_THEMES`

### Stale Server Process Masking New Async Endpoints
Static files reload on F5 but the running `HTTPServer` keeps old route handlers, so new async endpoints 404 against an old process.
* **Strict Rule:** **NEVER** assume a UI bug when a fresh endpoint 404s; restart the `server.py` listener and expose `server_build` capabilities.
* **Protected Code Anchors:** `src/server.py :: SERVER_BUILD_ID`, `web/github/index.html :: checkServerCapabilities`

### IMDb Title WAF And MangaUpdates Ambiguous NSFW Similarity
IMDb title pages return AWS WAF shells, and loose MangaUpdates similarity attaches wrong posters and false adult flags to short titles.
* **Strict Rule:** **NEVER** scrape `www.imdb.com/title/` and **NEVER** accept a loose MangaUpdates match as authoritative for NSFW or artwork.
* **Protected Code Anchors:** `src/media/poster_cache.py :: query_imdb_suggestion`, `src/media/poster_cache.py :: _title_similarity`, `src/media/poster_cache.py :: query_mangaupdates`

### Stale Static Iframe Cache On Local HTTPServer
`SimpleHTTPRequestHandler` sends `Last-Modified` without `Cache-Control`, so open portal iframes keep serving stale HTML and JS.
* **Strict Rule:** **NEVER** remove the `no-store` headers or the `?v=<server_build>` iframe suffix; both are what defeat this cache.
* **Protected Code Anchors:** `src/server.py :: DatabaseHandler.end_headers`, `web/index.html :: switchTab`

### Chart Canvas Destruction
Archived Obsidian plugin scope — re-instantiating Chart.js on the same canvas without destroying the previous instance leaves a ghost chart.
* **Strict Rule:** **NEVER** create a second chart on a canvas that already holds one; call `.destroy()` on the existing instance first.
* **Protected Code Anchors:** `src/hardware_planner_obsidian/src/view.ts`

### Single Rail 12V Transient Overshoot
Archived Obsidian plugin scope — Zen 3 plus high-draw GPU transient spikes can overshoot a 550W single-rail budget even when the static sum fits.
* **Strict Rule:** **NEVER** bypass the 550W single-rail transient ceiling in the archived planner; the guardrail is the whole point of the plugin.
* **Protected Code Anchors:** `src/hardware_planner_obsidian/src/psu.ts`

### Sidecar Preload CSS Variable Collision And Canvas LightDark
Antigravity `sidecar_sdk/preload.js` injects host `--muted`/`--border`/`--accent` inline onto `<html>`, and Chart.js `<canvas>` cannot parse raw CSS `light-dark(...)` strings from `getComputedStyle`.
* **Strict Rule:** **NEVER** use un-namespaced `:root` token names in sidecar shells (prefix with `--lx-*`), and **NEVER** pass raw `light-dark(...)` custom properties directly to Chart.js canvas options; resolve via `chartTheme()`.
* **Protected Code Anchors:** `web/ai/viewers/model_explorer_shell.html :: applyTheme`, `web/ai/viewers/model_explorer_shell.html :: chartTheme`

### Steam Appdetails Rate Limit And Public Deal Radar Privacy
`store.steampowered.com/api/appdetails` throttles around ~200 requests per 5 minutes, single-player games naturally lose launch CCU, and `Mostakim2005/database-manager` is a public repo where friend SteamIDs or personal ownership lists must never leak.
* **Strict Rule:** **NEVER** call `appdetails` uncached across deal batches, **NEVER** apply CCU decay penalties to single-player profiles (`ignore_ccu_decay: true`), and **NEVER** commit `friends_local.json`, `deals_live_cache.json`, `seen_deals.json`, or `owned_by` fields into git.
* **Protected Code Anchors:** `src/scrapers/steam_deal_radar.py :: get_cached_appdetails`, `src/scrapers/steam_deal_radar.py :: evaluate_deal_against_config`, `src/scrapers/steam_deal_radar.py :: build_public_snapshot`

### Zero-Fabrication Benchmarks & CSV-to-SQLite Boundary (`Rejected / Waived`)
Mathematically extrapolating or interpolating missing GPU/CPU FPS rows into `data/games/benchmarks.csv` (or stamping store URLs as benchmark sources) pollutes measured data and is **rejected**.
* **Strict Rule:** **NEVER** extrapolate or fabricate `avg_fps` / `low_1pct_fps` / `low_01pct_fps` rows in `data/games/benchmarks.csv`. Only ingest verified rows from cached public datasets (`%LOCALAPPDATA%\SharedLibraries\benchmark-datasets\`) or `yt-dlp` YouTube benchmark videos via `src/scrapers/real_benchmark_collector.py`.
* **Storage Architecture:** Keep `data/games/benchmarks.csv` as the plain-text Git source of truth and `*.sqlite` as gitignored compiled query artifacts rebuilt by `src/db_export.py`.
* **Protected Code Anchors:** `src/scrapers/real_benchmark_collector.py :: extract_measured_rows`, `src/db_export.py :: export_game_benchmarks`
