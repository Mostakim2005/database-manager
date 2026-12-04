# Architectural Decisions, Waivers & Landmines (`DECISIONS_AND_TRAPS.md`)
> **1-Line Summary:** Records architectural pivots, intentional waivers, who made each choice, and every engineering landmine never to touch. *(Decision reasoning and pivot maps live in `docs/modules/decisions-history.md`; full trap mechanics and remediation live in `docs/modules/traps-detail.md`; 1-line `[TRAP: <Slug>]` pointers live in root `AGENTS.md`.)*

## 1. Architectural Decisions, Pivots & Audit Waivers
*(Each entry keeps the decision, its linked surface, and who made it. Options considered and the rejected path are written out in `docs/modules/decisions-history.md`.)*

### [DECISION: Unified-Multi-Domain-Manager] | Aliases: multi domain hub, repo merge, database manager
> **1-Line Summary:** Consolidated AI models, PC game compatibility and hardware planning into one `Database Manager` repository instead of three drifting ones.
* **Links:** `[FEATURE: Registry-Driven-Dynamic-Portal-And-Isolated-SQLite]` | **Decision Maker:** `[DECIDED BY: HUMAN]` | **Full rationale:** `docs/modules/decisions-history.md`

### [DECISION: Zero-Dependency-Python-Backend] | Aliases: stdlib server, no pip, lightweight cli
> **1-Line Summary:** Server and CLI were built on the Python standard library so the app starts instantly with no virtualenv or `pip install`.
* **Links:** `[SUBSYSTEM: Cross-Domain-Federated-Hub]` | **Decision Maker:** `[DECIDED BY: AGENT - Approved by Human]` | **Full rationale:** `docs/modules/decisions-history.md`

### [DECISION: Multi-Tier-Scraper-Stack] | Aliases: scraper tiers, scrapling, httpx fallback, selectolax lexbor
> **1-Line Summary:** Scraping uses a tiered fallback (stdlib, then httpx/selectolax, then Scrapling) with non-destructive diff previews instead of one heavy browser stack.
* **Links:** `[SUBSYSTEM: Multi-Tier-Scraper-And-BD-Retail-Sync]` | **Decision Maker:** `[DECIDED BY: HUMAN]` | **Full rationale:** `docs/modules/decisions-history.md`

### [DECISION: Separated-Domain-SQLite-With-Federated-Hub] | Aliases: separated dbs, sqlite attach federation, data registry
> **1-Line Summary:** Split the monolithic SQLite file into per-domain databases unified by in-memory `ATTACH` and `data/registry.json`.
* **Links:** `[SUBSYSTEM: Cross-Domain-Federated-Hub]` | **Decision Maker:** `[DECIDED BY: HUMAN]` | **Full rationale:** `docs/modules/decisions-history.md`

### [DECISION: Multi-Axis-Taxonomy-Over-Single-Tag] | Aliases: taxonomy engine, multi axis classification, chinese oss
> **1-Line Summary:** Model and game metadata is classified on several declarative axes rather than a single flat category string.
* **Links:** `[SUBSYSTEM: Multi-Axis-Catalog-Taxonomy-Engine]` | **Decision Maker:** `[DECIDED BY: HUMAN]` | **Full rationale:** `docs/modules/decisions-history.md`

### [DECISION: Multi-Site-Consensus-And-Spread-Alerts] | Aliases: multi retailer price consensus, spread alert, dry run diff
> **1-Line Summary:** Every price and spec record requires multi-source consensus, with automatic >20% spread alerts before anything is written.
* **Links:** `[SUBSYSTEM: Multi-Site-Scraping-Pipeline]`, `[TRAP: Multi-Site-Retailer-Price-Spread-SKU-Mismatch]` | **Decision Maker:** `[DECIDED BY: HUMAN]` | **Full rationale:** `docs/modules/decisions-history.md`

### [DECISION: Manga-Manager-Consolidation] | Aliases: manga domain merge, comix crawler merge, fetch helper chrome impersonation
> **1-Line Summary:** The standalone Manga Manager was folded in as a SQLite/web domain with cached XML sitemaps kept out of git.
* **Links:** `[DECISION: Domain-Reorganization-PC-Media-And-VRAM-Decoupling]`, `[SUBSYSTEM: Media-Catalog-And-Adaptation-Pipeline]` | **Decision Maker:** `[DECIDED BY: HUMAN]` | **Full rationale:** `docs/modules/decisions-history.md`

### [DECISION: GitHub-Manager-Consolidation] | Aliases: github domain merge, github manager port 8765 collision, repo triage hub
> **1-Line Summary:** The standalone GitHub Manager was folded in as the `github` DevOps domain, resolving the `127.0.0.1:8765` AnkiConnect port collision.
* **Links:** `[SUBSYSTEM: GitHub-Repo-Triage-And-CI-Hub]` | **Decision Maker:** `[DECIDED BY: HUMAN]` | **Full rationale:** `docs/modules/decisions-history.md`

### [DECISION: Domain-Reorganization-PC-Media-And-VRAM-Decoupling] | Aliases: pc domain merge, ai vram removal, media rename, obsidian retirement, alpha 2 cutover
> **1-Line Summary:** Merged `hardware` + `cpus` + `pc_components` into `pc`, decoupled `ai` from local VRAM entirely, expanded `manga` into `media`, and enforced per-domain table isolation with 404 on retired routes.
* **Links:** `[FEATURE: Unified-PC-Domain-And-Compatibility-Engine]`, `[FEATURE: Media-Catalog-And-Adaptation-Hub]` | **Decision Maker:** `[DECIDED BY: HUMAN]` | **Full rationale:** `docs/modules/decisions-history.md`

### [DECISION: Rename-Ready-Registry-Groups-And-New-Domains] | Aliases: display_name aliases, domain groups, book domain, learning alias, phone domain
> **1-Line Summary:** Domain grouping, display names and aliases drive tabs, stats, CLI and routing dynamically, with `book` and `phone` scaffolded on the same footing.
* **Links:** `[FLOW: Registry-Domain-Rename-Flow]` | **Decision Maker:** `[DECIDED BY: HUMAN]` | **Full rationale:** `docs/modules/decisions-history.md`

### [DECISION: Unified-Steam-And-RTS-Games-Schema-v4] | Aliases: games schema v4, owned vs wishlist, steam integration
> **1-Line Summary:** The RTS wishlist and the personal Steam library were unified under one schema v4.0.0 with a single sets of genres and settings.
* **Links:** `[FEATURE: GameRank-Compatibility-And-PC-Link]` | **Decision Maker:** `[DECIDED BY: HUMAN]` | **Full rationale:** `docs/modules/decisions-history.md`

### [DECISION: Progressive-8-GPU-Benchmark-Ladder-And-CLIProxy-Integration] | Aliases: 8 gpu ladder, cliproxyapi integration, local vs web sync, cross domain nav
> **1-Line Summary:** Standardized benchmark collection on an 8-GPU ladder, added local-vs-web git drift tracking in gitignored state, and routed CLIProxyAPI through the backend.
* **Links:** `[SUBSYSTEM: GitHub-Repo-Triage-And-CI-Hub]`, `[SUBSYSTEM: GameRank-Compatibility-Engine]` | **Decision Maker:** `[DECIDED BY: HUMAN]` | **Full rationale:** `docs/modules/decisions-history.md`

### [DECISION: Live-TriSource-Strict-CurrentGen-AI-Sync] | Aliases: ai refresh, prune legacy llms, remove model_matrix, dense ai matrix, pareto labels
> **1-Line Summary:** Replaced frozen inline AI snapshots with a live tri-source pipeline restricted to 48 current-gen models, plus async refresh and readable dense tables.
* **Links:** `[SUBSYSTEM: AI-Model-Matrix-Pipeline]`, `[FLOW: Async-Refresh-Progress-Flow]` | **Decision Maker:** `[DECIDED BY: HUMAN]` | **Full rationale:** `docs/modules/decisions-history.md`

### [DECISION: Multi-Tier-Media-Franchise-Graph-And-Local-Poster-Cache] | Aliases: multi tier media, reddit tree view, nsfw toggle, local poster cache
> **1-Line Summary:** The media domain became a three-tier franchise graph with opt-in 18+ filtering, local poster caching, per-entry status and a Reddit-style tree.
* **Links:** `[FEATURE: Media-Catalog-And-Adaptation-Hub]`, `[SUBSYSTEM: Media-Catalog-And-Adaptation-Pipeline]` | **Decision Maker:** `[DECIDED BY: HUMAN]` | **Full rationale:** `docs/modules/decisions-history.md`

---

## 2. Do-Not-Touch Engineering Landmines (Traps)
*(Each trap is a stop sign: the strict rule plus the code it protects. The hidden mechanism, failure numbers and remediation detail are written out in `docs/modules/traps-detail.md`.)*

### [TRAP: String-Suffix-Context-Window-Parsing] | Aliases: 1M context, 200k tokens, ValueError int
> **1-Line Summary:** Upstream context windows arrive as `'1M'` / `'200k'` strings, so a bare `int()` throws `ValueError`.
* **Strict Rule:** **NEVER** call `int()` on a context-token field; always route it through `parse_context_window()`.
* **Protected Code Anchors:** `src/db_export.py :: parse_context_window`, `src/scrapers/multi_site_ai.py :: _parse_ctx_str`

### [TRAP: Selectolax-Lexbor-Deprecation-In-Python-3-13-Plus] | Aliases: modest backend deprecated, selectolax lexbor, HTMLParser import
> **1-Line Summary:** `selectolax 1.0+` deprecates the Modest backend, so `selectolax.parser.HTMLParser` warns or fails on newer Python.
* **Strict Rule:** **NEVER** import `selectolax.parser.HTMLParser` directly; import `LexborHTMLParser` with a graceful try/except fallback.
* **Protected Code Anchors:** `src/scrapers/adapters.py :: parse_bd_retail_html`, `src/scrapers/base.py :: fetch_tier1_httpx`

### [TRAP: Star-Tech-Price-Span-Concatenation] | Aliases: star tech price, price-new price-old, 39005000 bdt
> **1-Line Summary:** Star Tech cards hold sale and regular prices in sibling spans, so taking the container text merges them into one absurd number.
* **Strict Rule:** **NEVER** read `.p-item-price` text directly; target `.price-new` first and validate the result against sane GPU price bounds.
* **Protected Code Anchors:** `src/scrapers/bd_hardware.py :: parse_startech_results`

### [TRAP: SQLite-Dict-Parameter-Binding-Error] | Aliases: sqlite3 programmingerror type dict, binding parameter
> **1-Line Summary:** SQLite accepts only scalars, so binding a nested `dict` raises `sqlite3.ProgrammingError`.
* **Strict Rule:** **NEVER** bind a dict or list as a SQLite parameter; serialize with `json.dumps()` or extract scalars first.
* **Protected Code Anchors:** `src/db_export.py :: export_pc_domain`, `src/db_export.py :: export_ai_models`

### [TRAP: Motherboard-USB-C-DP-Alt-Mode-Absence] | Aliases: dp alt mode, pen display black screen, xp-pen artist 12
> **1-Line Summary:** Budget AM4 boards route USB 3.2 data only, so a single-cable pen display shows No Signal on the Type-C port.
* **Strict Rule:** **NEVER** assume a motherboard Type-C port carries DisplayPort; require 3-in-1 HDMI + USB-A to the GPU instead.
* **Protected Code Anchors:** `src/compatibility_engine.py :: evaluate_build`, `data/pc/pc.json :: motherboards`

### [TRAP: SMR-HDD-Gaming-IOWait-Freezes] | Aliases: smr vs cmr hdd, seagate barracuda lag, 100% disk usage
> **1-Line Summary:** SMR drives pay a read-modify-write penalty on small writes, freezing games during Steam or Windows background updates.
* **Strict Rule:** **NEVER** recommend SMR drives for a game library; keep games on NVMe or CMR media.
* **Protected Code Anchors:** `src/compatibility_engine.py :: evaluate_build`, `data/pc/pc.json :: hdds`

### [TRAP: High-TDP-Transient-Power-Spikes] | Aliases: psu trip, 550w cx550, transient excursion
> **1-Line Summary:** GPUs at or above 250W pull microsecond bursts up to 2.0x TDP that trip a 550W single-rail OCP even when continuous load looks safe.
* **Strict Rule:** **NEVER** size PSU safety from TDP alone; apply the 1.35x / 1.65x / 2.0x transient multipliers and flag `peak_spike > psu_capacity`.
* **Protected Code Anchors:** `src/compatibility_engine.py :: compute_transient_metrics`, `src/compatibility_engine.py :: _transient_multiplier`

### [TRAP: Effort-Simulation-Key-Mismatch] | Aliases: nan scores, ultra vs ultra_high, coding elo nan
> **1-Line Summary:** A `ultra` versus `ultra_high` key mismatch made effort-simulation scores compute as `NaN` across the matrix.
* **Strict Rule:** **NEVER** read an effort multiplier key without normalizing `ultra` and `ultra_high` to the same form.
* **Protected Code Anchors:** `src/scrapers/multi_site_ai.py :: _build_effort_simulation`, `web/ai/index.html :: normalizeEffortKey`

### [TRAP: Binary-Redirection-Encoding-In-Powershell] | Aliases: powershell redirect, utf8 bom corrupt
> **1-Line Summary:** PowerShell `>` redirection applies text encoding and corrupts binary downloads.
* **Strict Rule:** **NEVER** use `>` or `Out-File` for binary payloads; use `Invoke-WebRequest -OutFile` or `WriteAllBytes`.
* **Protected Code Anchors:** `src/update_models.ps1`

### [TRAP: JavaScript-Booleans-In-Python-Dictionaries] | Aliases: NameError name true is not defined, json literal in python
> **1-Line Summary:** Pasted JSON fixtures with lowercase `true` / `false` raise `NameError` inside Python source.
* **Strict Rule:** **NEVER** paste raw JSON literals into `.py` files; sanitize to `True` / `False` / `None` or parse with `json.loads`.
* **Protected Code Anchors:** `src/scrapers/multi_site_games.py :: normalize_game_record`, `src/scrapers/multi_site_ai.py :: _reconcile_live_sources`

### [TRAP: Multi-Site-Retailer-Price-Spread-SKU-Mismatch] | Aliases: spread alert, gpu sku mismatch, 20 percent price delta
> **1-Line Summary:** Comparing retailers by coarse chip name flags cooler-tier differences as a false >20% spread.
* **Strict Rule:** **NEVER** silently resolve a >20% spread; flag `spread_alert` and keep individual retailer prices for human review.
* **Protected Code Anchors:** `src/scrapers/multi_site_components.py :: reconcile_component_prices`, `src/scrapers/bd_hardware.py :: compute_live_price_sync`

### [TRAP: YouTube-Description-FPS-Regex-Noise] | Aliases: yt-dlp description fps, greedy regex benchmark
> **1-Line Summary:** Loose regex over video descriptions captures memory clock or monitor refresh figures as frame rates.
* **Strict Rule:** **NEVER** extract FPS from a bare number-plus-unit match; require benchmark chapter context or explicit `avg` / `1% low` wording.
* **Protected Code Anchors:** `src/scrapers/benchmark_ingest.py :: parse_ytdlp_metadata`

### [TRAP: Int-Object-Has-No-Attribute-Is-Integer-Python-3-11] | Aliases: AttributeError int has no attribute is_integer, python 3.11 compatibility
> **1-Line Summary:** `int.is_integer()` does not exist on Python 3.10/3.11, which is what CI runs.
* **Strict Rule:** **NEVER** call `.is_integer()` on a value that may be an `int`; guard with `isinstance` or wrap in `float()`.
* **Protected Code Anchors:** `src/scrapers/multi_site_components.py :: _clean_num`, `src/scrapers/multi_site_components.py :: parse_price`

### [TRAP: Manga-Jikan-And-JS-Rendered-Search-Pages] | Aliases: api.jikan.moe timeout, viki iqiyi empty html, comix spa cloudflare
> **1-Line Summary:** Jikan times out from this host, `comix.to/browse` is SPA/Cloudflare gated, and Viki/iQIYI return 200 shells with no server-rendered results.
* **Strict Rule:** **NEVER** treat an empty HTTP 200 shell as proof a title has no adaptation; probe sitemaps and reachable APIs instead.
* **Protected Code Anchors:** `src/media/crawler.py :: fetch_sitemaps`, `src/media/fetch_helper.py :: safe_get`, `src/media/adaptation_refresh.py :: probe_public_adaptation_sources`

### [TRAP: Obsidian-Manhua-Vault-Outlander-Preservation] | Aliases: Movie Links.md rename, Outlander section overwrite, retired obsidian sync
> **1-Line Summary:** Obsidian markdown write-back was retired, and private MEGA links from the personal Outlander note must never reach public JSON.
* **Strict Rule:** **NEVER** commit private file-host links, and **NEVER** reintroduce `sync_vault.py` write-back; `Database Manager` JSON/SQLite is canonical.
* **Protected Code Anchors:** `data/media/media_catalog.json`, `src/media/franchise_builder.py :: build_multi_tier_catalog`

### [TRAP: Schema-Json-Range-Bounds-Must-Be-Arrays] | Aliases: db_verify TypeError int str, range bounds min max
> **1-Line Summary:** `db_verify.py` unpacks range bounds positionally, so `{min, max}` objects iterate over their string keys and crash.
* **Strict Rule:** **NEVER** author `ranges` as objects; every bound is a two-element `[min, max]` array.
* **Protected Code Anchors:** `src/db_verify.py :: verify_domain`

### [TRAP: GitHub-Live-Cache-Private-Repo-Leak] | Aliases: github cache.json leak, repos_public redaction, is_private filter
> **1-Line Summary:** Live scans capture private repositories, so committing the raw cache would publish private names and commits.
* **Strict Rule:** **NEVER** commit `live_cache.json`, `sync_state.json` or `local_roots.json`, and always filter `is_private` when writing `repos_public.json`.
* **Protected Code Anchors:** `src/github/scanner.py :: write_public_snapshot`, `src/github/scanner.py :: redact_public_repos`

### [TRAP: GitHub-Latest-Run-And-Conclusion-None] | Aliases: NoneType object has no attribute get, conclusion upper None, exporter crash
> **1-Line Summary:** Repos without Actions store `latest_run: None` and in-progress runs store `conclusion: None`, crashing naive chained `.get()` calls.
* **Strict Rule:** **NEVER** chain `.get()` on a possibly-`None` field; unwrap with `r.get("latest_run") or {}` and handle a `None` conclusion explicitly.
* **Protected Code Anchors:** `src/github/exporter.py :: _format_ci_badge`, `src/github/scanner.py :: triage_repositories`

### [TRAP: Dataview-Fork-Push-Timestamp-Anomaly] | Aliases: dataview triage, pushed_at false positive, push commit drift
> **1-Line Summary:** GitHub bumps `pushed_at` on metadata touches, which would file dormant forks like `dataview-fork` under the 0–4 day bucket.
* **Strict Rule:** **NEVER** bucket a repo from `pushed_at` alone; compare the newest commit date and flag a stale push anomaly when they diverge.
* **Protected Code Anchors:** `src/github/scanner.py :: triage_repositories`, `src/github/scanner.py :: _PUSH_COMMIT_ANOMALY_GAP_DAYS`

### [TRAP: Steam-Storesearch-Sequel-Ranking-And-Bundle-Prices] | Aliases: steam storesearch sequel, delisted steam appid, ghostrunner 2 mismatch
> **1-Line Summary:** Steam search ranks sequels above exact matches, and delisted or bundled apps omit `price_overview`.
* **Strict Rule:** **NEVER** take `items[0]` blindly and **NEVER** read a missing `price_overview` as free-to-play.
* **Protected Code Anchors:** `src/scrapers/multi_site_games.py :: fetch_steam_metadata`, `src/scrapers/multi_site_games.py :: build_record_from_steam`

### [TRAP: Gradient-Heading-Fill-Inheritance-And-HTML-Mojibake] | Aliases: transparent badge text, utf8 mojibake, webkit-text-fill-color, charset utf-8
> **1-Line Summary:** `-webkit-text-fill-color: transparent` inherits into nested badges and makes them invisible, while PowerShell re-encoding double-encodes UTF-8 into mojibake.
* **Strict Rule:** **NEVER** put badges inside a gradient-filled heading, and **NEVER** drop `; charset=utf-8` or round-trip HTML through PowerShell strings.
* **Protected Code Anchors:** `src/server.py :: DatabaseHandler.guess_type`, `web/ai/index.html :: PROVIDER_THEMES`

### [TRAP: Stale-Server-Process-Masking-New-Async-Endpoints] | Aliases: port 8770 404 refresh, server_build capabilities, stale server.py
> **1-Line Summary:** Static files reload on F5 but the running `HTTPServer` keeps old route handlers, so new async endpoints 404 against an old process.
* **Strict Rule:** **NEVER** assume a UI bug when a fresh endpoint 404s; restart the `server.py` listener and expose `server_build` capabilities.
* **Protected Code Anchors:** `src/server.py :: SERVER_BUILD_ID`, `web/github/index.html :: checkServerCapabilities`

### [TRAP: IMDb-Title-WAF-And-MangaUpdates-Ambiguous-NSFW-Similarity] | Aliases: imdb 202 waf, mangaupdates false adult tag, innocent nsfw mismatch
> **1-Line Summary:** IMDb title pages return AWS WAF shells, and loose MangaUpdates similarity attaches wrong posters and false adult flags to short titles.
* **Strict Rule:** **NEVER** scrape `www.imdb.com/title/` and **NEVER** accept a loose MangaUpdates match as authoritative for NSFW or artwork.
* **Protected Code Anchors:** `src/media/poster_cache.py :: query_imdb_suggestion`, `src/media/poster_cache.py :: _title_similarity`, `src/media/poster_cache.py :: query_mangaupdates`

### [TRAP: Stale-Static-Iframe-Cache-On-Local-HTTPServer] | Aliases: iframe cached html, media old ui, cache-control no-store, portal iframe v param
> **1-Line Summary:** `SimpleHTTPRequestHandler` sends `Last-Modified` without `Cache-Control`, so open portal iframes keep serving stale HTML and JS.
* **Strict Rule:** **NEVER** remove the `no-store` headers or the `?v=<server_build>` iframe suffix; both are what defeat this cache.
* **Protected Code Anchors:** `src/server.py :: DatabaseHandler.end_headers`, `web/index.html :: switchTab`

### [TRAP: Chart-Canvas-Destruction] | Aliases: chart js duplicate canvas, archived obsidian plugin
> **1-Line Summary:** Archived Obsidian plugin scope — re-instantiating Chart.js on the same canvas without destroying the previous instance leaves a ghost chart.
* **Strict Rule:** **NEVER** create a second chart on a canvas that already holds one; call `.destroy()` on the existing instance first.
* **Protected Code Anchors:** `src/hardware_planner_obsidian/src/view.ts`

### [TRAP: Single-Rail-12V-Transient-Overshoot] | Aliases: zen 3 psu guardrail, archived obsidian plugin
> **1-Line Summary:** Archived Obsidian plugin scope — Zen 3 plus high-draw GPU transient spikes can overshoot a 550W single-rail budget even when the static sum fits.
* **Strict Rule:** **NEVER** bypass the 550W single-rail transient ceiling in the archived planner; the guardrail is the whole point of the plugin.
* **Protected Code Anchors:** `src/hardware_planner_obsidian/src/psu.ts`

### [TRAP: Sidecar-Preload-CSS-Variable-Collision-And-Canvas-LightDark] | Aliases: sidecar contrast inversion, preload css vars, light-dark chartjs
> **1-Line Summary:** Antigravity `sidecar_sdk/preload.js` injects host `--muted`/`--border`/`--accent` inline onto `<html>`, and Chart.js `<canvas>` cannot parse raw CSS `light-dark(...)` strings from `getComputedStyle`.
* **Strict Rule:** **NEVER** use un-namespaced `:root` token names in sidecar shells (prefix with `--lx-*`), and **NEVER** pass raw `light-dark(...)` custom properties directly to Chart.js canvas options; resolve via `chartTheme()`.
* **Protected Code Anchors:** `web/ai/viewers/model_explorer_shell.html :: applyTheme`, `web/ai/viewers/model_explorer_shell.html :: chartTheme`
