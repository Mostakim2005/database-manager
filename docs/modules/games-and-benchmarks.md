# Games, Benchmarks & Storage Advisor (Deep Dive)

> Deep-dive companion to `docs/ARCHITECTURE.md`. Owns the GameRank diagram, the walkthrough, and the `Code Anchors` for the `games` domain.

## GameRank Compatibility Engine
Subsystem entry: `[SUBSYSTEM: GameRank-Compatibility-Engine]`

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
Subsystem entry: `[SUBSYSTEM: GameRank-Compatibility-Engine]`

* **Plain-English Walkthrough:** `benchmarks.csv` is the single place measured or projected frame rates live, keyed by the 8 canonical GPU slugs and pinned to the `AMD Ryzen 5 5600GT` baseline. `db_hub.py` joins those rows to `pc.pc_gpus` so a benchmark can be read next to the card's VRAM, TDP and 550W verdict. If a new game skips a ladder rung the join goes quiet for that rung, which is why the ladder rule is mandatory in root `AGENTS.md`.

* **Code Anchors:**
  * `src/db_hub.py :: query_game_benchmarks_with_pc`
  * `src/db_hub.py :: query_games_storage_summary`
  * `src/db_export.py :: export_game_benchmarks`
  * `src/db_export.py :: export_pc_games`
