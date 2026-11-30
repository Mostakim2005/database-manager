# Decision History & Pivot Rationale (Deep Dive)

> Deep-dive companion to `docs/DECISIONS_AND_TRAPS.md`. Each section expands one `[DECISION: <Slug>]` index entry with the rejected path, the chosen path, and the pivot diagrams. Entry summaries stay in the main file; nothing here is a duplicate header.

## 1. Unified Multi-Domain Manager
Entry: `[DECISION: Unified-Multi-Domain-Manager]` — `[DECIDED BY: HUMAN]`

* **Original user intention:** Eliminate fragmented datasets spread across `OpenCode\AI Rank`, `OpenCode\GameRank` and `hardware-planner.zip` by uniting them under the Agentic Harness standard.
* **Rejected:** Keep three disconnected repositories, which meant three web servers, three local CI scripts and three documentation suites drifting apart.
* **Chosen:** One `Database Manager` hub with modular domains, one tabbed portal, one SQLite compilation pipeline and one documentation suite.
* **Why it matters:** Maintaining three repos produced schema drift and inconsistent docs; the hub gives one port (`8770`), one CLI and one relational store.

```mermaid
flowchart LR
    %% Color Definitions (Obsidian & GitHub compatible)
    classDef failedNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff
    classDef activeNode fill:#15803d,stroke:#14532d,color:#ffffff

    subgraph Failed["Fragmented Datasets (Rejected)"]
        A1([Scattered folders in OpenCode and a zip archive]):::failedNode -->|diverging schemas| A2[Three servers, three CI scripts, missing docs]:::failedNode
    end

    subgraph Active["Unified Hub (Active)"]
        B1([Database Manager Hub]):::activeNode -->|single-port layout| B2[One portal, one SQLite pipeline, one CLI]:::activeNode
    end

    subgraph Legend["Legend (Color Guide)"]
        L1([Red = Rejected Fragmented Approach]):::failedNode
        L2([Green = Active Unified Approach]):::activeNode
    end
```

## 2. Zero-Dependency Python Backend
Entry: `[DECISION: Zero-Dependency-Python-Backend]` — `[DECIDED BY: AGENT - Approved by Human]`

* **Original user intention:** The local server and CLI must run instantly on any machine, with no virtualenv and no pip packages to maintain.
* **Rejected:** FastAPI/Uvicorn or Express.js, which bring virtualenvs, `node_modules` and perpetual dependency maintenance.
* **Chosen:** Built-in `http.server`, `socketserver` and `sqlite3` from the standard library.

## 3. Multi-Tier Scraper Stack
Entry: `[DECISION: Multi-Tier-Scraper-Stack]` — `[DECIDED BY: HUMAN]`

* **Original user intention:** Ingest live hardware prices and benchmark data from hostile or bot-protected sites without hard-crashing when optional dependencies are missing.
* **Rejected:** Playwright or Selenium for everything, which bloats CI and burns 500MB+ of disk and memory per run.
* **Chosen:** Tier 0 `urllib` + regex (zero packages, works in CI), Tier 1 `httpx` + `selectolax.lexbor` (roughly 10x faster parsing), Tier 2 Scrapling (TLS-fingerprint resilience for protected sites like Bikroy).
* **Why it matters:** Offline CI and GitHub Actions still pass with no extras installed, while a developer machine with `requirements-scrapers.txt` can do live fetches.

## 4. Separated Domain SQLite With Federated Hub
Entry: `[DECISION: Separated-Domain-SQLite-With-Federated-Hub]` — `[DECIDED BY: HUMAN]`

* **Original user intention:** Let each domain be refreshed, validated and extended independently without touching or locking unrelated datasets.
* **Rejected:** A single monolithic `database.sqlite`, where a migration in one domain risks corrupting unrelated ones.
* **Chosen:** Domain-isolated files with `_meta` SHA-256 metadata tracked in `data/registry.json`, federated on demand through `ATTACH DATABASE` in `src/db_hub.py :: open_federated_connection`.

## 5. Multi-Axis Taxonomy Over Single Tag
Entry: `[DECISION: Multi-Axis-Taxonomy-Over-Single-Tag]` — `[DECIDED BY: HUMAN]`

* **Original user intention:** Categorize AI models by geopolitical origin, weights openness, modality and architecture, and games by pacing, perspective and strategy tier.
* **Rejected:** A single `category: "RTS"` or `type: "Open"` string, which erases distinctions such as Chinese open-source breakthroughs (DeepSeek, Qwen) or APM-heavy micro versus macro strategy.
* **Chosen:** Multi-axis JSON taxonomies plus classifier utilities in `src/catalog_classifier.py`.
* **Why it matters:** Enables precise questions like "Chinese open-source models with coding ELO above 1200" or "slow-paced strategy titles" without schema changes.

## 6. Multi-Site Consensus And Spread Alerts
Entry: `[DECISION: Multi-Site-Consensus-And-Spread-Alerts]` — `[DECIDED BY: HUMAN]`

* **Original user intention:** Stop single-retailer anomalies, out-of-stock ghost pricing or wrong specs from corrupting the local database.
* **Rejected:** Trust one retailer (Star Tech only, or OpenRouter only) and overwrite values unconditionally.
* **Chosen:** Query three or more sources per domain, store `retailer_prices` / `sources` provenance, pick the lowest in-stock BDT price, and flag spreads above 20% as `spread_alert` for human review.

## 7. Manga Manager Consolidation
Entry: `[DECISION: Manga-Manager-Consolidation]` — `[DECIDED BY: HUMAN]`

* **Original user intention:** Retire another standalone local-only repo by folding its 104-title catalog, `comix.to` sitemap matcher, Obsidian `Manhua Links.md` sync and planned adaptation/link-health pipelines into the hub.
* **Rejected:** Keep `Manga Manager` separate, or commit 15MB of raw XML sitemaps to git.
* **Chosen:** Port the modules, register the catalog and SQLite domain, gitignore `sitemaps/*.xml`, expose the API and portal tab, and preserve the `curl_cffi` to `urllib` fallback in the fetch helper.
* **Later outcome:** This domain was subsequently expanded into `media` — see `[DECISION: Domain-Reorganization-PC-Media-And-VRAM-Decoupling]`.

## 8. GitHub Manager Consolidation
Entry: `[DECISION: GitHub-Manager-Consolidation]` — `[DECIDED BY: HUMAN]`

* **Original user intention:** Eliminate the port collision with AnkiConnect (`127.0.0.1:8765`) and stop maintaining a duplicate stdlib HTTP server and docs suite.
* **Rejected:** Keep GitHub Manager standalone on a reassigned port with a raw `cache.json` that included private repositories.
* **Chosen:** Port scanner, exporter and CLI into `src/github/`, redact private repos out of `repos_public.json`, gitignore the live cache, compile `github.sqlite`, rewrite the UI with `createElement`/`textContent`, and guard `POST` routes with loopback `Host`/`Origin` checks plus a non-blocking scan lock.

## 9. Domain Reorganization: PC, Media And VRAM Decoupling
Entry: `[DECISION: Domain-Reorganization-PC-Media-And-VRAM-Decoupling]` — `[DECIDED BY: HUMAN]`

* **Original user intention:** Remove overlap across PC hardware datasets, delete the meaningless AI-to-VRAM mapping (`ai` is API pricing, benchmarks and capability tiers), turn `manga` into a multi-format `media` hub, bind `games` tightly to `pc`, and retire removed endpoints cleanly.
* **Rejected:** Keep `hardware`, `cpus` and `pc_components` separate behind legacy `/api/hardware` aliases, keep `v_local_ai_vram_fit`, and keep writing back to Obsidian `Manhua Links.md`.
* **Chosen:** Merge all PC parts into `data/pc/pc.json`, delete `v_local_ai_vram_fit` and `/api/cross/ai-vram-fit`, join `games.game_benchmarks` with `pc.pc_gpus` as `v_game_benchmarks_with_pc`, canonicalize GameRank GPU IDs, move `manga` to `media` with `franchise_id`/`relations`, isolate table creation per domain in `compile_separated_domains`, and return HTTP 404 on retired routes.

```mermaid
flowchart LR
    %% Color Definitions (Obsidian & GitHub compatible)
    classDef oldNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff
    classDef newNode fill:#15803d,stroke:#14532d,color:#ffffff

    O1([hardware + cpus + pc_components]):::oldNode -->|unified into| N1[(data/pc/pc.json and pc.sqlite)]:::newNode
    O2([manga + Obsidian Manhua Links.md]):::oldNode -->|expanded, Obsidian retired| N2[(data/media/media_catalog.json and media.sqlite)]:::newNode
    O3([AI x local VRAM fit view]):::oldNode -->|deleted| N3[(ai.sqlite: pricing and benchmarks only)]:::newNode
    N1 <-->|v_games_by_gpu and v_game_benchmarks_with_pc| N4[(data/games/games.sqlite)]:::newNode

    subgraph Legend["Legend (Color Guide)"]
        L1([Red = Retired Overlap and Coupling]):::oldNode
        L2([Green = Clean Domain Boundaries]):::newNode
    end
```

## 10. Rename-Ready Registry Groups And New Domains
Entry: `[DECISION: Rename-Ready-Registry-Groups-And-New-Domains]` — `[DECIDED BY: HUMAN]`

* **Original user intention:** Support phone plus app/game tracking and personal book tracking, and make future renames (`Book` to `Learning`) effortless.
* **Rejected:** Hardcode tab names and buttons in `web/index.html` and require exact folder-key matches everywhere.
* **Chosen:** Drive portal groups, tabs and stats from `/api/status` and `data/registry.json`, resolve aliases everywhere through `resolve_domain_key`, and ship full schema, SQLite and safe-DOM UI for `book` (with `learning` / `reading` aliases) and `phone`.
* **Why it matters:** Consolidation also removed the `:8765` conflict and brought SQLite querying, `_meta` freshness, schema verification and unified CLI search to the GitHub catalog.

## 11. Unified Steam And RTS Games Schema v4
Entry: `[DECISION: Unified-Steam-And-RTS-Games-Schema-v4]` — `[DECIDED BY: HUMAN]`

* **Context:** The original research list carried 48 `wishlist` titles while the personal Steam library carried 105 `owned` titles.
* **Chosen:** One schema v4.0.0 (`ownership`, `steamAppId`, `companions`, 12 genres, 6 settings) in a single `games.json` with synchronized `games.js` mirrors, normalized by `normalize_game_record()`, deduplicating four prior scraper duplicates and aligning the `benchmarks.csv` slugs (`aoe2-de`, `aoe4`, `coh3`, `civ6`, `twwh3`, `sins2`).
* **Why it matters:** Every title now connects uniformly to `pc` GPUs and NVMe/HDD advice through the hub, and a new title can be added with one `--add-steam` run.

## 12. Progressive 8-GPU Benchmark Ladder And CLIProxy Integration
Entry: `[DECISION: Progressive-8-GPU-Benchmark-Ladder-And-CLIProxy-Integration]` — `[DECIDED BY: HUMAN]`

* **What changed:**
  1. Standardized `data/games/taxonomy.json :: benchmark_gpu_ladder` and root `AGENTS.md` on the 8 progressive GPUs (`vega-7-igpu`, `rx-580-8gb`, `gtx-1660-super`, `rtx-2060-super`, `rx-6600`, `rtx-2070`, `rtx-3060`, `rtx-2070-super`), so every refresh updates all eight configurations together.
  2. Kept local filesystem paths, dirty-tree status and web/local deletion tracking strictly inside gitignored state files rather than polluting the public snapshot or breaking its JSON list schema.
  3. Proxied all CLIProxyAPI (`127.0.0.1:8317/v1`) model queries and Google/Antigravity account checks through the loopback backend instead of calling the proxy port from browser JavaScript.
* **Why:** Preserves public-repository privacy, keeps deployment stdlib-only, keeps safe-DOM XSS resistance intact, and keeps hardware scaling consistent across every game entry.

## 13. Live Tri-Source Strict Current-Gen AI Sync
Entry: `[DECISION: Live-TriSource-Strict-CurrentGen-AI-Sync]` — `[DECIDED BY: HUMAN]`

* **What changed:**
  1. Rewrote the AI scraper to reconcile OpenRouter pricing/context, Models.dev capabilities/benchmarks and Artificial Analysis leaderboard HTML, removing superseded generations (`Claude 3.5/4.5/4.6`, `GPT-4o`, `Gemini 2.0/3.5`, `Qwen 2.5`, `DeepSeek V3/R1`, `GLM-4`, `Llama 3.x`) and fixing prefix/case mismatches plus negative sentinel pricing (`$-1000000`).
  2. Added CSRF-guarded `POST /api/ai/refresh`, `POST /api/ai/refresh/cancel` and `GET /api/ai/refresh/status`, with `update_models.ps1` delegating to the Python pipeline.
  3. Removed the duplicate `web/ai/model_matrix/` bundle while retaining the vendored Chart.js, and rebuilt the AI UI to hydrate live, default to compact dense tables, and render collision-avoiding Pareto labels.
* **Why:** Eliminates UI/backend count divergence (26 versus 52 versus live), keeps the newest releases one click away, and makes dense tables readable without hovering.

## 14. Multi-Tier Media Franchise Graph And Local Poster Cache
Entry: `[DECISION: Multi-Tier-Media-Franchise-Graph-And-Local-Poster-Cache]` — `[DECIDED BY: HUMAN]`

* **What changed:**
  1. Deduplicated and imported 11 new franchises from the Obsidian catalog (including the explicit 18+ `Secret Class` tagged `nsfw: true`, and excluding private `mega.nz` links), then backfilled linked text, comic, anime, donghua, movie and TV sub-entries across existing titles.
  2. Added a poster cache that pulls artwork and synopses from AniList GraphQL, MangaUpdates, IMDb suggestion JSON, TVmaze and Wikipedia, downloading images into gitignored local storage served through a cache route.
  3. Rebuilt the media UI so franchise headers span full width above the three-column tier grid (removing staggered tier baselines), with per-card collapse, a native dialog lightbox, status selects, universal collapse/expand and a Reddit-style nested tree.
* **Why:** Every medium gets its own poster, synopsis, link pills and reading/watching status while GitHub stays lightweight and 18+ filtering stays clean.
