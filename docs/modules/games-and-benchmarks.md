# Games, Benchmarks & Storage Advisor (Deep Dive)

> Deep-dive companion to `docs/ARCHITECTURE.md`. Owns the GameRank diagram, the walkthrough, and the `Code Anchors` for the `games` domain.

## GameRank Compatibility Engine
Subsystem entry: `GameRank Compatibility Engine`

* **Plain-English Walkthrough:** Steam and SteamSpy metadata are normalized into one schema covering ownership, specs, install size and storage advice. The browser loads those records plus `benchmarks.csv`, then applies the active GPU tier: GPU margin, CPU demand and HDD penalties become a 0–100 score with a Great / OK / Struggle verdict and a matching storage recommendation. Changing the GPU dropdown re-scores everything client-side, so no request is needed to see a hypothetical upgrade.

```mermaid
flowchart LR
    %% Color Definitions (Obsidian & GitHub compatible)
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef dataNode fill:#15803d,stroke:#14532d,color:#ffffff

    S0([Steam Store, Player and SteamSpy APIs]):::startNode -->|multi_site_games.py normalizes| G1[(data/games/games.json)]:::dataNode
    B0[(data/games/benchmarks.csv 8-GPU ladder)]:::dataNode -->|GET /api/games/benchmarks| G5
    G1 -->|195 records: 105 owned + 90 wishlist| G2[js/rank.js scoring and disk advisor]:::processNode
    G3([User filters ownership, genre, GPU, preset]):::startNode -->|inputs filter and GPU tier| G2
    G2 -->|applies GPU margin plus CPU and HDD penalties| G4[0-100 score and SSD recommendation]:::processNode
    G4 -->|assigns Great / OK / Struggle| G5([js/render.js cards, table and store CTAs]):::startNode

    subgraph Legend["Legend (Color Guide)"]
        L1[(Green = Catalog and Benchmark Data)]:::dataNode
        L2[Teal = Scoring and Storage Heuristic]:::processNode
        L3([Blue = External API and User Interaction]):::startNode
    end
```

* **Code Anchors:**
  * `src/scrapers/multi_site_games.py :: normalize_game_record`
  * `src/scrapers/multi_site_games.py :: build_record_from_steam`
  * `src/scrapers/multi_site_games.py :: fetch_steam_metadata`
  * `src/scrapers/multi_site_games.py :: apply_games_update`
  * `src/scrapers/multi_site_games.py :: infer_storage_advice`
  * `data/games/taxonomy.json :: benchmark_gpu_ladder`
  * `web/games/js/rank.js :: compatScoreFor`
  * `web/games/js/rank.js :: computeUpgradedCompat`
  * `web/games/js/app.js :: hydrateLiveBenchmarks`
  * `web/games/js/app.js :: renderStorageAdvisor`
  * `web/games/js/render.js :: compactFpsSummary`
  * `web/games/js/render.js :: showDetail`

## Benchmark Ladder & `pc` Join
Subsystem entry: `GameRank Compatibility Engine`

* **Plain-English Walkthrough:** `benchmarks.csv` is the single place measured or projected frame rates live, keyed by the 8 canonical GPU slugs and pinned to the `AMD Ryzen 5 5600GT` baseline. `db_hub.py` joins those rows to `pc.pc_gpus` so a benchmark can be read next to the card's VRAM, TDP and 550W verdict. If a new game skips a ladder rung the join goes quiet for that rung, which is why the ladder rule is mandatory in root `AGENTS.md`.

* **Code Anchors:**
  * `src/db_hub.py :: query_game_benchmarks_with_pc`
  * `src/db_hub.py :: query_games_storage_summary`
  * `src/db_export.py :: export_game_benchmarks`
  * `src/db_export.py :: export_pc_games`

## Game Awards (2011–2026), Port Watch & GPU Cross-Link
Subsystem entry: `GameRank Compatibility Engine`

* **Plain-English Walkthrough:** `tga_ingest.py` collects all 2011–2026 Spike VGA/VGX and The Game Awards winners, nominees, and featured entries into `data/games/game_awards.json` (validated by `data/games/awards_schema.json`) while explicitly preserving console exclusives (`pc_status="console_exclusive"`). PC titles hydrate `gpuMinTier`, `gpuRecTier`, `cpuDemand`, and `installGB` from Steam so `web/games/js/awards.js` scores them using `web/games/js/rank.js :: compatScoreFor` / `computeUpgradedCompat` and `src/db_hub.py :: query_game_awards_by_gpu` joins them with `pc.pc_gpus` (including 550W PSU safety). `tga_port_watch.py` periodically scans console exclusives across Steam Storesearch, PCGamingWiki Cargo API, and optional Tavily/Wikipedia fallback for official or unofficial PC ports, while `POST /api/games/add-from-award` promotes any PC award entry into `games.json` for full 8-GPU tracking.

* **Code Anchors:**
  * `src/scrapers/tga_ingest.py :: collect_all_awards`
  * `src/scrapers/tga_ingest.py :: enrich_award_record_from_steam`
  * `src/scrapers/tga_port_watch.py :: scan_console_exclusives`
  * `src/scrapers/tga_port_watch.py :: start_background_port_watch`
  * `src/db_export.py :: export_game_awards`
  * `src/db_hub.py :: query_game_awards_by_gpu`
  * `src/db_verify.py :: verify_domain`
  * `src/server.py :: load_game_awards_data`

## Steam Deal Radar (`BD/USD`), Friend Tagging & Telegram Digest
Subsystem entry: `GameRank Compatibility Engine`

* **Plain-English Walkthrough:** `steam_deal_radar.py` discovers active Steam deals and Free-to-Keep giveaways across CheapShark, IsThereAnyDeal API v2 (`country="BD"`), and public Steam Wishlists, caches `appdetails?cc=bd` in gitignored `deals_cache.sqlite` (14-day TTL), and hydrates live CCU, ITAD `players.recent/peak` retention, overall vs. recent Steam reviews, median reviewer playtime, and inferred GPU tiers. `evaluate_deal_against_config` applies declarative rules from `data/games/deal_profiles.json` (skipping CCU decay on single-player archetypes), `tag_ownership_and_awards` attaches `owned_by` / `friend_owned_solo` without dropping co-op titles, `.github/workflows/games-deal-digest.yml` sends daily Telegram alerts while the PC is off (caching `seen_deals.json`), and `web/games/js/deals.js` serves the `Deals Radar (BD/USD)` tab + Profile Editor modal on `:8770`.

* **Code Anchors:**
  * `src/scrapers/steam_deal_radar.py :: run_deal_radar`
  * `src/scrapers/steam_deal_radar.py :: evaluate_deal_against_config`
  * `src/scrapers/steam_deal_radar.py :: tag_ownership_and_awards`
  * `src/scrapers/steam_deal_radar.py :: build_public_snapshot`
  * `src/scrapers/steam_deal_radar.py :: send_telegram_digest`
  * `src/server.py :: load_deals_radar_data`
