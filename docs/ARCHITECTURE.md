# System Architecture & Visual Flows (`ARCHITECTURE.md`)
> **1-Line Summary:** Single living visual map of how Database Manager works, why we chose each tool, canonical implementation code anchors, color-coded subsystem/flows, and safe extension recipes. *(Deep dives and their diagrams live in `docs/modules/`; build and test commands live in root `AGENTS.md`.)*

## 1. High-Level Visual System Map
* **Plain-English Overview:** A zero-dependency Python backend serves one local portal on `127.0.0.1:8770`. The portal asks `data/registry.json` which domains exist and how to group them, then embeds that domain's safe-DOM dashboard in an iframe. Each dashboard fetches JSON from a REST endpoint, which reads the committed catalog under `data/` (or the compiled SQLite copy) and renders it. Cross-domain questions — which games run on which GPU, how much storage the library needs — are answered by attaching the isolated per-domain SQLite files in memory rather than duplicating tables.

```mermaid
flowchart TB
    %% Color Definitions (Obsidian & GitHub compatible)
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef dataNode fill:#15803d,stroke:#14532d,color:#ffffff
    classDef outputNode fill:#6b21a8,stroke:#581c87,color:#ffffff

    User([User / Developer]):::startNode -->|HTTP on port 8770| Portal[Registry-Driven Portal]:::outputNode
    User -->|terminal commands| CLI[CLI Search & Verify Tools]:::processNode

    subgraph Backend["Python Standard Library Services (src/)"]
        Server[server.py HTTP + REST]:::processNode
        Compiler[db_export.py Compiler]:::processNode
        Hub[db_hub.py ATTACH Hub]:::processNode
        DomainEngines["compatibility_engine.py / catalog_classifier.py / media / github / scrapers"]:::processNode
        CLI -->|reads catalogs directly| Registry
    end

    subgraph DataLayer["7 Registered Domains (data/)"]
        Registry[data/registry.json — groups, display names, aliases]:::dataNode
        Catalogs[(pc, games, ai, media, book, phone, github JSON catalogs)]:::dataNode
        SQLite[(database.sqlite + per-domain data/DOMAIN/DOMAIN.sqlite)]:::dataNode
    end

    subgraph WebDashboards["Safe-DOM Domain Views (web/)"]
        PCView[PC Parts & PSU Guard]:::outputNode
        GameView[GameRank & GPU Simulator]:::outputNode
        AIView[LLM Pricing & Matrix]:::outputNode
        MediaView[Media & Adaptations]:::outputNode
        BookView[Book Collection]:::outputNode
        PhoneView[Phone & Apps Matrix]:::outputNode
        GitHubView[GitHub Repos & CI]:::outputNode
    end

    Registry -->|drives tabs, groups and stats| Server
    Catalogs --> Server
    Catalogs --> Compiler
    Compiler -->|compiles| SQLite
    SQLite -->|ATTACH for cross-domain views| Hub
    Hub --> Server
    DomainEngines --> Server
    Server -->|JSON REST responses| Portal
    Portal -->|iframe per domain| PCView
    Portal -->|iframe per domain| GameView
    Portal -->|iframe per domain| AIView
    Portal -->|iframe per domain| MediaView
    Portal -->|iframe per domain| BookView
    Portal -->|iframe per domain| PhoneView
    Portal -->|iframe per domain| GitHubView

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = User Entrypoint]):::startNode
        L2[Teal = Python Processing & Server Engine]:::processNode
        L3[(Green = Registry, Datasets & SQLite Storage)]:::dataNode
        L4[Purple = Registry-Driven Web Dashboards]:::outputNode
    end
```

* **Code Anchors:**
  * `src/server.py :: DatabaseHandler.do_GET`
  * `src/server.py :: search_databases`
  * `src/db_export.py :: compile_separated_domains`
  * `src/db_hub.py :: open_federated_connection`
  * `web/index.html :: buildPortalChrome`
  * `web/shared/nav.js :: buildNav`

## 2. Tech Stack & Why We Chose It

| Layer | Tool / Library | Plain-English Reason Why |
| :--- | :--- | :--- |
| **Backend & CLI** | Python 3.10+ standard library | `http.server`, `sqlite3`, `csv` and `json` need zero `pip install`, so the portal starts instantly on any machine and CI needs no virtualenv. |
| **Relational Storage** | SQLite 3 (isolated + consolidated) | Each domain compiles to its own `data/<domain>/<domain>.sqlite` plus a consolidated `data/database.sqlite`, then joins cross-domain in memory via `ATTACH DATABASE` without table duplication. |
| **Web Interface** | Vanilla HTML5 / modern CSS / ES6 | Zero-build safe-DOM (`createElement` + `textContent`) dashboards shaped at runtime by `data/registry.json`, so renaming a domain needs no code edit. |
| **Visual Charts** | Chart.js (vendored + CDN) | Lightweight canvas charting for the Pareto frontier, cost curves, and transient power meters; `web/ai/vendor/chart.umd.min.js` keeps it offline-capable. |
| **Optional Scraping** | `httpx` + `selectolax` + Scrapling | Tiered fallback keeps the stdlib path working when these are absent; the extras only unlock speed and anti-bot resilience on the developer machine. |
| **Media Lookup CLI** | Go (`tools/media-lookup-cli/`) | A single static binary for cross-language media ID lookup from `SharedLibraries`, callable from any shell without a Python environment. |
| **Verification & CI** | PowerShell + GitHub Actions | Dual path: fast Windows mirror via `local-ci.ps1` with patch-ready reports, authoritative cloud run via `ci.yml`. |

## 3. Core Subsystems & Visual Feature Flows
*(Each entry keeps its summary here; the diagram, walkthrough and `Code Anchors` live in the linked deep-dive module.)*

### [SUBSYSTEM: PSU-Transient-Guard-Engine] | Aliases: psu excursion, spike calculator, ocp checker
> **1-Line Summary:** Physics-based electrical load and transient spike calculator that keeps every build inside a 550W single-rail power supply.
* **Links:** `[FEATURE: Unified-PC-Domain-And-Compatibility-Engine]`, `[TRAP: High-TDP-Transient-Power-Spikes]`
* **Deep Dive:** `docs/modules/pc-compatibility-and-psu.md` (diagram + code anchors)

### [SUBSYSTEM: Full-Rig-Compatibility-Validator] | Aliases: compatibility validator, pc build checker, peripheral guard
> **1-Line Summary:** Rule-based validation engine checking socket, RAM generation, PCIe bandwidth, PSU headroom and peripheral cable constraints in one pass.
* **Links:** `[FEATURE: Unified-PC-Domain-And-Compatibility-Engine]`, `[TRAP: Motherboard-USB-C-DP-Alt-Mode-Absence]`, `[TRAP: SMR-HDD-Gaming-IOWait-Freezes]`
* **Deep Dive:** `docs/modules/pc-compatibility-and-psu.md`

### [SUBSYSTEM: Multi-Tier-Scraper-And-BD-Retail-Sync] | Aliases: scraper stack, bd retail sync, star tech scraper
> **1-Line Summary:** Multi-tier fallback architecture (Tier 1 httpx/selectolax down to Tier 0 urllib/regex) that scrapes retail pricing with non-destructive diff previews.
* **Links:** `[FEATURE: Multi-Site-Catalog-Expansion-And-Scrapers]`, `[TRAP: Star-Tech-Price-Span-Concatenation]`
* **Deep Dive:** `docs/modules/pc-compatibility-and-psu.md`

### [SUBSYSTEM: Multi-Site-Scraping-Pipeline] | Aliases: multi site scrapers, retail reconciliation, fallback tiers
> **1-Line Summary:** Reconciles live pricing, hardware specs and LLM telemetry across three or more independent sources per domain, with spread alerts and an `--apply` write gate.
* **Links:** `[FEATURE: Multi-Site-Catalog-Expansion-And-Scrapers]`, `[TRAP: Multi-Site-Retailer-Price-Spread-SKU-Mismatch]`
* **Deep Dive:** `docs/modules/pc-compatibility-and-psu.md`

### [SUBSYSTEM: GameRank-Compatibility-Engine] | Aliases: vega 7 simulator, game benchmark flow, fps preset
> **1-Line Summary:** Heuristic scoring, storage advice and the 8-GPU progressive benchmark table that evaluates 195 owned/wishlist titles against a Ryzen 5 5600GT baseline and simulated upgrades.
* **Links:** `[FEATURE: GameRank-Compatibility-And-PC-Link]`, `[TRAP: Steam-Storesearch-Sequel-Ranking-And-Bundle-Prices]`
* **Deep Dive:** `docs/modules/games-and-benchmarks.md` (diagram + code anchors)

### [SUBSYSTEM: AI-Model-Matrix-Pipeline] | Aliases: ai pipeline, models dev, openrouter sync, artificial analysis
> **1-Line Summary:** Live tri-source reconcile (`OpenRouter` + `Models.dev` + `Artificial Analysis`) plus async UI hydration for 48 strict current-gen models.
* **Links:** `[FEATURE: AI-Model-Benchmark-And-Pricing-Matrix]`, `[FLOW: Async-Refresh-Progress-Flow]`, `[TRAP: Effort-Simulation-Key-Mismatch]`
* **Deep Dive:** `docs/modules/ai-and-taxonomy.md` (diagram + code anchors)

### [SUBSYSTEM: Multi-Axis-Catalog-Taxonomy-Engine] | Aliases: catalog taxonomy, llm classifier, rts taxonomy
> **1-Line Summary:** Multi-axis classifier that tags AI models by origin and capability tier, and games by tactical pacing, using declarative taxonomy JSON.
* **Links:** `[FEATURE: AI-Model-Benchmark-And-Pricing-Matrix]`, `[DECISION: Multi-Axis-Taxonomy-Over-Single-Tag]`
* **Deep Dive:** `docs/modules/ai-and-taxonomy.md`

### [SUBSYSTEM: Cross-Domain-Federated-Hub] | Aliases: db hub, in memory attach, cross domain views
> **1-Line Summary:** In-memory SQLite `ATTACH` federation that joins isolated domain databases into `games` ⇄ `pc` views while keeping `ai` strictly decoupled from local VRAM.
* **Links:** `[FEATURE: Registry-Driven-Dynamic-Portal-And-Isolated-SQLite]`, `[FLOW: SQLite-Compile-And-Federate-Flow]`, `[DECISION: Separated-Domain-SQLite-With-Federated-Hub]`
* **Deep Dive:** `docs/modules/github-and-federation.md`

### [SUBSYSTEM: Media-Catalog-And-Adaptation-Pipeline] | Aliases: media pipeline, manga, manhua, light novel, anime, donghua, movie, tv series, poster cache
> **1-Line Summary:** Multi-tier franchise builder, public-API metadata enricher, gitignored local poster cache, sitemap matcher and async refresh pipeline feeding `media.sqlite`.
* **Links:** `[FEATURE: Media-Catalog-And-Adaptation-Hub]`, `[TRAP: Manga-Jikan-And-JS-Rendered-Search-Pages]`, `[TRAP: IMDb-Title-WAF-And-MangaUpdates-Ambiguous-NSFW-Similarity]`
* **Deep Dive:** `docs/modules/media-books-and-phone.md` (diagram + code anchors)

### [SUBSYSTEM: Book-And-Phone-Catalog-Domains] | Aliases: book domain, phone domain, learning alias, mobile games matrix, alexandria sync
> **1-Line Summary:** Privacy-safe Alexandria sync, EPUB and device cover resolution, schema contracts, REST endpoints and safe-DOM UIs for the `book` and `phone` domains.
* **Links:** `[FEATURE: Book-Collection-And-Reading-Tracker]`, `[FEATURE: Phone-Specs-And-App-Support-Catalog]`, `[TRAP: Obsidian-Manhua-Vault-Outlander-Preservation]`
* **Deep Dive:** `docs/modules/media-books-and-phone.md`

### [SUBSYSTEM: GitHub-Repo-Triage-And-CI-Hub] | Aliases: github manager, repo triage, ci health, fork drift, local sync, cliproxyapi
> **1-Line Summary:** Async `gh api` scanner with live progress and cancel, local-vs-web git drift reconciliation, loopback CLIProxyAPI AI assistant, privacy redaction and Markdown export.
* **Links:** `[FEATURE: GitHub-Repositories-And-CI-Hub]`, `[FLOW: Async-Refresh-Progress-Flow]`, `[TRAP: GitHub-Live-Cache-Private-Repo-Leak]`, `[TRAP: Dataview-Fork-Push-Timestamp-Anomaly]`
* **Deep Dive:** `docs/modules/github-and-federation.md` (diagram + code anchors)

### [FLOW: Async-Refresh-Progress-Flow] | Aliases: refresh progress bar, cancel refresh, background scan, single repo refresh
> **1-Line Summary:** How a "Refresh" click becomes a visible, cancellable background job without ever blocking the browser or the HTTP thread.
* **Links:** `[SUBSYSTEM: AI-Model-Matrix-Pipeline]`, `[SUBSYSTEM: GitHub-Repo-Triage-And-CI-Hub]`, `[TRAP: Stale-Server-Process-Masking-New-Async-Endpoints]`
* **Plain-English Walkthrough:** The dashboard paints the progress card first, then POSTs to a `/refresh` route. The server starts a worker thread, immediately answers `{started: true}`, and the page polls a `/refresh/status` route until `running` flips false. Cancel is a separate POST that sets a shared `threading.Event`, which the worker checks between items, so it stops without killing the process. If the page gets a 404 it means the in-memory server is older than the HTML — that is the stale-server trap, not a network fault.
* **Code Anchors:**
  * `src/github/scanner.py :: start_background_refresh`
  * `src/github/scanner.py :: get_refresh_status`
  * `src/github/scanner.py :: cancel_background_refresh`
  * `src/scrapers/multi_site_ai.py :: start_background_ai_refresh`
  * `src/media/adaptation_refresh.py :: start_background_media_refresh`
  * `web/github/index.html :: startPollingRefreshStatus`

### [FLOW: SQLite-Compile-And-Federate-Flow] | Aliases: db export, per domain sqlite, attach federation, table isolation
> **1-Line Summary:** Catalog JSON becomes isolated per-domain SQLite files, then becomes cross-domain answers, in three inspectable stages.
* **Links:** `[SUBSYSTEM: Cross-Domain-Federated-Hub]`, `[FEATURE: Registry-Driven-Dynamic-Portal-And-Isolated-SQLite]`, `[TRAP: SQLite-Dict-Parameter-Binding-Error]`
* **Plain-English Walkthrough:** `db_export.py` reads `data/registry.json`, opens each domain folder, and writes only that domain's tables plus a `_meta` row into its own `.sqlite` file; the same run also rebuilds the consolidated `database.sqlite`. `db_hub.py` later opens an in-memory connection, attaches as many of those files as exist, and creates the cross-domain views on top, so a missing domain degrades to "no data" instead of a crash. `db_verify.py` is the gate that checks each domain against its `schema.json` contract before anyone trusts the join.
* **Code Anchors:**
  * `src/db_export.py :: compile_separated_domains`
  * `src/db_export.py :: compile_database`
  * `src/db_hub.py :: open_federated_connection`
  * `src/db_hub.py :: query_domain_health`
  * `src/db_verify.py :: verify_all`

### [FLOW: Registry-Domain-Rename-Flow] | Aliases: display name, aliases, rename domain, portal tabs, learning alias
> **1-Line Summary:** Renaming a domain (`book` → `learning`) is a `data/registry.json` edit that ripples through tabs, stats, aliases and CLI with no source change.
* **Links:** `[FEATURE: Registry-Driven-Dynamic-Portal-And-Isolated-SQLite]`, `[DECISION: Rename-Ready-Registry-Groups-And-New-Domains]`
* **Plain-English Walkthrough:** The portal boots by asking `/api/status` and `/api/domains`, which read `groups`, `display_name`, `short_label` and `aliases` straight out of the registry. A route like `/api/domain/learning` is accepted because `resolve_domain_key` maps the alias back to the real folder key before anything touches disk. That is why new labels and shortcut names are configuration, not code.
* **Code Anchors:**
  * `data/registry.json :: cross_domain_views`
  * `src/db_hub.py :: resolve_domain_key`
  * `src/db_verify.py :: resolve_domain_key`
  * `web/index.html :: renderOverviewHub`
  * `web/index.html :: resolveTargetTab`

## 4. Recipes: How to Add New Things Safely
* **To add or override an AI model / effort variant:** run `python src/ai_explorer.py --upsert-id <id> --set-effort <tier> ... --apply-overrides` (persists to `data/ai/manual_overrides.json` across refreshes), or run `python src/scrapers/multi_site_ai.py --live --apply` and re-run the AI smoke command in root `AGENTS.md`.
* **To add a game or a benchmark run:** append the record to `data/games/games.json`, mirror it into `data/games/games.js` and `web/games/data/games.js`, fill all 8 ladder GPUs in `data/games/benchmarks.csv`, then rebuild with `python src/db_export.py` so the `pc` joins pick it up.
* **To add a PC part:** insert it into the matching category array in `data/pc/pc.json`, then run `python src/db_export.py` and `python src/db_verify.py --domain pc`.
* **To rename a domain label or add an alias:** edit `display_name`, `short_label`, `unit_label`, `aliases` or `group` in `data/registry.json`; the portal, `/api/status`, `/api/domains` and `/api/domain/<alias>` all follow.
* **To add a brand-new domain:** run `python src/db_export.py --init-domain <name>`, write the contract in `data/<name>/schema.json` (using `[min, max]` arrays for `ranges`), add records, then register a schema creator in `src/db_export.py :: SCHEMA_CREATORS` and rebuild.
* **To change a subsystem flow:** update the diagram in the matching `docs/modules/` file in place, refresh its `Code Anchors`, and bump the `Links:` line in this file if the connections changed.
