# Product Intent & Feature Map (`PRODUCT.md`)
> Permanent source of truth for what Database Manager must do and feel like, linking every active feature to its architecture flow, trap guards and verification test. *(Implementation code anchors live in `docs/ARCHITECTURE.md`.)*

## 1. Core Vision & User Experience Intent
* **What This App Does (Plain English):** Consolidates 7 cleanly scoped domains into one zero-dependency local hub (`127.0.0.1:8770`): unified PC hardware and build compatibility (`pc`), the owned Steam library plus a strategy/RTS wishlist benchmarked against real GPUs and storage (`games`), API pricing and model intelligence (`ai`, decoupled from local VRAM), interconnected multi-format media and adaptations (`media`), a personal book tracker (`book`, rename-ready for `learning`/`reading`), mobile specs with supported apps and games (`phone`), and repository/CI health telemetry (`github`).
* **How It Must Feel to Use:** Ultra-fast, zero-dependency, local-first dashboards with dark GitHub-style chrome, registry-driven grouped navigation that makes domain renames painless, instant client-side filtering, strictly table-isolated per-domain SQLite files, and equal footing for the terminal CLI and the REST API.

## 2. Active Features (Do Not Break)

### Unified PC Domain And Compatibility Engine
One PC catalog of 82 parts across 12 categories with 550W PSU transient checks and full-rig compatibility validation.
* **User Intention (Non-Negotiable):** Maintain one canonical `pc` source of truth for all desktop hardware — 10 CPUs, 15 GPUs (including the Steam-hardware reference GTX 1060 / RX 580 and the RTX 2060 Super / 2070 / 2070 Super upgrade path), 9 motherboards, 6 RAM kits, 8 SSDs, 5 HDDs, 4 PSUs, 6 monitors, 4 TVs, 5 keyboards, 5 mice and 5 graphics tablets — preventing socket/DDR mismatches, drawing-tablet DP-Alt-Mode traps, SMR gaming stutter and microsecond PSU over-current trips.
* **Visual / UI Behavior:** One dashboard in `web/pc/index.html` combining category browsing, 550W transient spike gauges, multi-retailer BD pricing, and full-build validation served by `/api/pc`, `/api/pc/gpus`, `/api/pc/cpus`, `/api/pc/check-build` and `/api/cross/check-build`.
* **Verified By:** `tests/test_compatibility_and_classifiers.py :: TestCompatibilityEngine.test_catches_socket_ddr_psu_tv_and_smr_issues` and `tests/test_compatibility_and_classifiers.py :: TestCompatibilityEngine.test_default_5600gt_rx6600_build_is_compatible`

### GameRank Compatibility And PC Link
195 owned and wishlist titles scored against a Ryzen 5 5600GT baseline, with 488 benchmark rows across the canonical 8-GPU ladder, a storage advisor, and direct `pc` cross-links.
* **User Intention (Non-Negotiable):** Keep the 105 owned Steam titles and 90 researched wishlist titles in one schema v4.0.0 structure (`ownership`, `steamAppId`, `companions`, `specs`, `hddSp`, `storageAdvice`), and populate progressive benchmarks for the user's Ryzen 5 5600GT plus all 8 ladder GPUs (`vega-7-igpu`, `rx-580-8gb`, `gtx-1660-super`, `rtx-2060-super`, `rx-6600`, `rtx-2070`, `rtx-3060`, `rtx-2070-super`) every time a game or benchmark is added.
* **Visual / UI Behavior:** `web/games/index.html` with All / Owned / Wishlist and 12 genre filters, a live Disk Footprint and SSD/HDD advisor bar, a canonical `pc`-keyed GPU simulator dropdown, `460:215` Steam CDN covers with genre-themed SVG fallbacks, compact 2×2 telemetry cards surfacing active-GPU FPS and install size, one-click Store CTAs in both Card and Table views, a Progressive GPU FPS Scaling table inside the detail modal, and companion/test-server badges.
* **Verified By:** `tests/test_multidb_and_scrapers.py :: TestMultiSiteCatalogExpansion.test_multi_site_games_expansion` and `tests/test_multidb_and_scrapers.py :: TestMultiSiteCatalogExpansion.test_cross_domain_benchmarks_and_storage_summary`

### Game Awards 2011 To 2026 And Console Port Watch
1,069 winner, nominee, and featured entries across 15+ years (Spike VGAs 2011–2013 + The Game Awards 2014–2026), explicitly tracking console exclusives for official/unofficial PC ports and scoring PC entries against the Vega 7 / 8-GPU upgrade ladder.
* **User Intention (Non-Negotiable):** Keep every TGA/Spike VGA winner, nominee, and featured title—including console exclusives (`pc_status: "console_exclusive"`) without polluting `benchmarks.csv` with fake PC FPS rows—periodically scan console exclusives for official Steam/PCGamingWiki or unofficial fan/decompilation PC ports, and cross-reference PC entries with the same GPU/PSU compatibility simulator and 1-click wishlist addition.
* **Visual / UI Behavior:** `Game Awards (2011–2026) & Port Watch` safe-DOM tab in `web/games/index.html` with Year, Result (`GOTY Winners`, `Winners`, `Nominees`, `Featured`), `PC Status` (`Native PC`, `Official PC Port`, `Unofficial PC Port`, `Console Exclusive`), `Catalog Link`, synced GPU Upgrade Simulator dropdown, async `Check Console Ports` progress bar, and detail modal with `+ Add to Wishlist & GPU Catalog` (`POST /api/games/add-from-award`).
* **Verified By:** `tests/test_game_awards.py :: TestGameAwardsIngestAndPortWatch.test_wikitext_parsers_and_aggregation_preserve_console_exclusives` and `tests/test_game_awards.py :: TestGameAwardsSqliteHubAndHttp.test_awards_http_endpoints_and_csrf_guards`

### Steam Deal Radar BD USD And Friend Tagging
Category-aware daily Steam discount tracker (`BD / USD`) with declarative user-editable profiles (`data/games/deal_profiles.json`), SQLite `appdetails` caching, friend library ownership badges (`Owned by: <Friend>`), and a PC-off GitHub Actions Telegram daily digest.
* **User Intention (Non-Negotiable):** Surface both established healthy multiplayer hits (guarding against dead/dying lobbies via live CCU + `recent / peak` retention + recent review %) and fresh indie/co-op gems without rigid hardcoded genre rules, tag solo vs. co-op games owned by friends (`friends_local.json` / `FRIENDS_JSON` kept private out of git), run daily via GitHub Actions even while the PC is off, and score every deal against the user's Vega 7 / upgrade GPU ladder.
* **Visual / UI Behavior:** `Deals Radar (BD/USD)` safe-DOM tab in `web/games/index.html` with Profile, Play Mode (`SP / Online Co-op / Local Co-op / PvP`), Max Price, synced GPU Upgrade Simulator, `Hide Friend-Owned Solo`, `Hide Owned by Me`, `ATL / Free Only`, `Award Winners Only`, async `Refresh Live Deals` progress bar, visual `Edit Filter Profiles` modal (`POST /api/games/deal-profiles`), and `+ Add to Wishlist & GPU Catalog` (`POST /api/games/add-from-deal`).
* **Verified By:** `tests/test_games_deal_radar.py :: TestDealRadarRulesAndPrivacy.test_profile_evaluation_distinguishes_dead_br_review_bomb_coop_and_sp`, `tests/test_games_deal_radar.py :: TestDealRadarRulesAndPrivacy.test_public_snapshot_strips_personal_and_friend_fields`, and `tests/test_games_deal_radar.py :: TestDealRadarHttpEndpoints.test_deals_and_profiles_endpoints_and_csrf`

### AI Model Benchmark And Pricing Matrix
Live tri-source verified pricing, Artificial Analysis v5 intelligence/speed/ELO and origin-tier classification for 48 strict current-gen models, decoupled from local VRAM.
* **User Intention (Non-Negotiable):** Track active 2026 frontier and top free/open-weights models directly from OpenRouter, Models.dev and the Artificial Analysis leaderboard, prune legacy 2024/early-2025 clutter and duplicate UI bundles, and keep the matrix readable with dense multi-row layouts, provider colour-coding, offline geometric SVG logos, a Group-by-Provider toggle, collapsible sections, non-overlapping Pareto labels and zero UTF-8 mojibake.
* **Visual / UI Behavior:** Labelled `LLM` in portal nav and status (`data/registry.json`), served by `web/ai/index.html` from live `/api/ai`; supports async Refresh Live AI (`POST /api/ai/refresh`) with progress and cancel, a dense Multi-Row versus Wide Single-Row toggle across both benchmark and 30-task tables, collapsible `<details>` accordions on Charts / Matrix / Tasks, a clickable provider legend, Smart / All / Hover Pareto scatter labels, `✦ Effort Explorer` (`web/ai/viewers/model_explorer_shell.html`, also reusable standalone via `src/ai_explorer.py` and `/api/ai/variants`) for concrete per-effort benchmarks, blended token/cache pricing, base-model `%` deltas, family-colored charts, Auto/Dark/Light theme toggle, hover explanations on column headers and chart tabs, scroll-preserving row/model hiding, and disk-persisted model/column/theme preferences (`/api/ai/prefs`), plus `✦ Gemini 4 Matrix` (`web/ai/viewers/gemini4_matrix.html`).
* **Verified By:** `tests/test_multidb_and_scrapers.py :: TestMultiSiteCatalogExpansion.test_multi_source_ai_reconciliation`, `tests/test_multidb_and_scrapers.py :: TestMultiSiteCatalogExpansion.test_aa_rsc_effort_variants_and_explorer_shell`, `tests/test_multidb_and_scrapers.py :: TestMultiSiteCatalogExpansion.test_ai_explorer_prefs_persistence`, and the CLI smoke command `python src/catalog_classifier.py --ai --chinese-oss`

### Media Catalog And Adaptation Hub
A 147-franchise, 381-entry catalog uniting light novels, comics, anime, donghua, movies and TV series through `franchise_id` / `parent_id` / `relations`, with local poster caching, API synopses, link pills and opt-in 18+ filtering.
* **User Intention (Non-Negotiable):** Model full adaptation chains — text source to visual comic to motion and live-action sub-entries, with distinct cards where multiple seasons or films exist — while preserving `Outlander` without private MEGA links, keeping 18+ entries toggleable and hidden by default, and caching downloaded posters locally inside gitignored storage instead of Obsidian markdown sync.
* **Visual / UI Behavior:** `web/media/index.html` renders a uniform-baseline 3-tier Franchise Matrix (Tier 1 Text Source, Tier 2 Visual/Comic, Tier 3 Motion and Screen) with prominent franchise borders, chronological and per-subdomain latest sorting (`release_year`, `added_at`, `updated_at`), a Reddit-style collapsible nested thread tree, per-card collapsible details, a native `<dialog>` poster lightbox, per-entry Watch/Read status selects (`POST /api/media/status`), per-entry and per-franchise live link probing, a `Show NSFW / 18+` switch, universal Collapse/Expand controls, and an async Refresh and Cache Posters progress bar.
* **Verified By:** `tests/test_multidb_and_scrapers.py :: TestMediaDomainIntegration.test_media_multi_tier_nsfw_and_local_poster_cache`, `tests/test_multidb_and_scrapers.py :: TestMediaDomainIntegration.test_media_shared_mappings_and_discover_offline` and the CLI smoke command `python src/media/cli.py --doctor --json`

### Book Collection And Reading Tracker
A personal library catalog of 3,618 books — 13 curated with Open Library covers plus 3,605 sanitized Alexandria volumes across 191 subjects — backed by a gitignored local map for EPUB covers and file launching.
* **User Intention (Non-Negotiable):** Track owned, wishlist and currently-reading books alongside the whole `E:\Books` Alexandria catalog without committing local machine paths or utility shortcuts to GitHub, and keep labels and aliases flexible enough in `data/registry.json` to rename the domain (for example `Book` to `Learning`) without code rewrites.
* **Visual / UI Behavior:** A safe-DOM paginated card view (zero `innerHTML`) in `web/book/index.html` with 2:3 covers (extracted EPUB artwork via `/api/book/cover`, Open Library art, subject-coloured SVG fallbacks), a KPI strip, subject/source/ownership/reading/format filters, a Sync E:\Books Library trigger, a detail modal with Open Local File, and `/api/book` plus `/api/domain/learning` alias routing.
* **Verified By:** `tests/test_database_manager.py :: TestServerCliAndHttp.test_books_public_catalog_privacy_and_phone_images` and the CLI smoke command `python src/db_verify.py --domain learning`

### Phone Specs And App Support Catalog
A device specification catalog covering SoC, GPU, RAM, display refresh, battery and charging, BDT/USD pricing, thumbnails and verified supported-games and supported-apps matrices.
* **User Intention (Non-Negotiable):** Compare smartphones on real hardware capability (Snapdragon or Exynos silicon, RAM, LTPO/AMOLED panels, charging wattage) and on practical app and game compatibility profiles rather than marketing copy.
* **Visual / UI Behavior:** A safe-DOM dashboard (zero `innerHTML`) in `web/phone/index.html` with verified device thumbnails plus bespoke vector silhouette fallbacks, SoC/RAM/brand filters, dual supported-games and supported-apps badges (`locked`, `smooth`, `playable`, `supported`), and `/api/phone`.
* **Verified By:** `tests/test_database_manager.py :: TestServerCliAndHttp.test_books_public_catalog_privacy_and_phone_images` and `tests/test_database_manager.py :: TestServerCliAndHttp.test_http_endpoints_headers_and_cors`

### GitHub Repositories And CI Hub
DevOps domain tracking 36 public repositories with activity triage, async refresh with progress and cancel, local-vs-web git drift reconciliation, a loopback AI assistant and Markdown audit exports.
* **User Intention (Non-Negotiable):** Track every repository from the same portal on port `8770`, redact private metadata and local workspace paths out of the committed `repos_public.json` into gitignored cache files, show immediate visual progress during live scans (including detecting an outdated `server.py` still holding the port), reconcile local folders against GitHub for deletions and dirty state, reach CLIProxyAPI only through the backend, render strictly with safe DOM in a GitHub Primer Dark layout, and guard every `POST` with loopback `Origin`/`Host` checks.
* **Visual / UI Behavior:** A grouped `DevOps` tab or standalone `web/github/index.html` using GitHub.com Primer Dark tokens (`#0d1117`): repository rows with language dot, stars/forks, visibility, release tag and CI pills plus an inline Quick Resync button, a Compact Table toggle, Sort & Clear Filters controls, an immediate `#refresh-progress-card` with cancel, a stale-server flash banner, a keyboard-navigable subtab bar with URL-hash sync, a Local Sync tab with validated roots and local git tags, CLIProxyAPI status/account/model selector with AI Executive Report, Refresh Summary and Copy buttons, a native `<dialog>` Inspect modal surfacing Releases & Tags, Unbuilt/Unreleased commit gaps, authors and clickable commit links, persistent error toasts, and a Repo Doctor.
* **Verified By:** `tests/test_github_domain.py :: TestGitHubDomain.test_github_http_endpoints_and_post_csrf_guard`, `tests/test_github_domain.py :: TestGitHubDomain.test_rate_limit_abort_preserves_existing_live_cache`, and `tests/test_github_domain.py :: TestGitHubDomain.test_single_repo_refresh_preserves_global_freshness_and_validates_slug`

### Registry Driven Dynamic Portal And Isolated SQLite
A dynamic grouped portal with an Overview Hub and cross-domain AI ask bar, a shared domain switcher, alias-aware routing, strictly table-isolated per-domain SQLite builds and `games` ⇄ `pc` federation.
* **User Intention (Non-Negotiable):** Let users move from the Overview Hub (`#home`) to any domain and directly between standalone domain pages without the browser Back button, support painless domain renames through `display_name`, `short_label`, `aliases` and `group` in `data/registry.json`, guarantee every `data/<domain>/<domain>.sqlite` holds strictly its own tables plus `_meta`, and retire pre-reorg legacy routes cleanly with a 404.
* **Visual / UI Behavior:** The default `#home` Overview Hub renders domain health cards and the Global Cross-Domain AI Assistant (`POST /api/agent/ask`); the header renders group-clustered tabs with `0`–`7` keyboard shortcuts; `web/shared/nav.js` injects a sticky cross-domain bar whenever a domain page is opened standalone, hiding itself automatically inside iframes; and `@media (max-width: 720px)` layouts keep portal headers, sticky nav, and domain grids single-screen and horizontally overflow-free at `360px` mobile viewports.
* **Verified By:** `tests/test_multidb_and_scrapers.py :: TestMultiDomainHubAndVerify.test_domain_health_and_cross_domain_views` and `tests/test_database_manager.py :: TestDbExport.test_separated_domain_sqlite_table_isolation`

### Multi Site Catalog Expansion And Scrapers
A multi-tier scraping and consensus pricing engine feeding PC hardware (Star Tech, Ryans, UCC into `data/pc/pc.json`), game benchmarks and AI catalogs, with `--dry-run` diff safety.
* **User Intention (Non-Negotiable):** Prevent single-retailer bias and destructive overwrites through multi-source consensus, BDT spread alerts above 20%, and offline CI compatibility via the Tier 0 stdlib fallback.
* **Visual / UI Behavior:** CLI execution only — a `--dry-run` diff table is always shown before the opt-in `--apply` persistence step.
* **Verified By:** `tests/test_multidb_and_scrapers.py :: TestScrapersAndDryRunDiff.test_dry_run_diff_and_tier_probe` and `tests/test_multidb_and_scrapers.py :: TestScrapersAndDryRunDiff.test_bd_hardware_offline_diff_and_benchmark_ingest`

## 3. Planned Features & App-Merge Wishlist

### One Click Fork Sync Button
An opt-in UI action that fast-forwards behind-upstream forks via `gh repo sync` straight from the GitHub Repos tab.
* **User Intention:** Let zero-conflict forks already flagged in the drift column be synchronized without leaving the dashboard, gated behind loopback CSRF checks and fast-forward validation.

### Automated Benchmark Sync
A scheduled GitHub Actions workflow that periodically queries OpenRouter and Models.dev for newly released models.
* **User Intention:** Keep the AI matrix current with frontier releases without anyone running a script by hand.

### DuckDB In Browser WASM
Embed DuckDB-WASM in the portal for an interactive SQL console over the compiled databases directly in the browser.
* **User Intention:** Give power users direct SQL querying without needing the Python backend running.

### CSV And Playnite Library Export
Export filtered GameRank lists and compatibility verdicts as CSV or Playnite-compatible JSON from the dashboard.
* **User Intention:** Let filtered Owned/Wishlist tables and upgrade scores leave the app for spreadsheets or an external launcher catalog.
