# PC Compatibility, Power & Retail Scraping (Deep Dive)

> Deep-dive companion to `docs/ARCHITECTURE.md`. Owns the PSU diagram, the plain-English walkthroughs, and every `Code Anchors` line for the `pc` domain. The entry summaries stay in `ARCHITECTURE.md` so the main map stays under 250 lines.

## PSU Transient Guard Engine
Subsystem entry: `[SUBSYSTEM: PSU-Transient-Guard-Engine]`

* **Plain-English Walkthrough:** You pick a candidate GPU. The engine reads its TDP, picks the transient multiplier for that power class, and computes a peak microsecond spike of GPU draw plus an 85W platform base. That peak — not the continuous wattage — is what it compares against the 550W single-rail ceiling. Below the ceiling you get a safe or caution badge; above it you get an explicit OCP trip risk.

```mermaid
flowchart LR
    %% Color Definitions (Obsidian & GitHub compatible)
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef passNode fill:#15803d,stroke:#14532d,color:#ffffff
    classDef failNode fill:#b91c1c,stroke:#7f1d1d,color:#ffffff

    H1([Candidate GPU selected]):::startNode -->|reads TDP| H2[Pick excursion multiplier 1.35x / 1.65x / 2.0x]:::processNode
    H2 -->|applies formula| H3[Peak spike = GPU TDP x multiplier + 85W base]:::processNode
    H3 -->|compares to 550W rail| H4{Peak above 550W?}:::processNode
    H4 -->|no| H5([Safe or Caution badge]):::passNode
    H4 -->|yes| H6([OCP trip risk warning]):::failNode

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = Selection]):::startNode
        L2[Teal = Electrical Formula]:::processNode
        L3([Green = Safe Headroom]):::passNode
        L4([Red = Trip Risk]):::failNode
    end
```

* **Code Anchors:**
  * `src/compatibility_engine.py :: compute_transient_metrics`
  * `src/compatibility_engine.py :: _transient_multiplier`
  * `data/pc/pc.json :: transient_rules`
  * `web/pc/index.html :: updateCalculator`

## Full-Rig Compatibility Validator
Subsystem entry: `[SUBSYSTEM: Full-Rig-Compatibility-Validator]`

* **Plain-English Walkthrough:** A whole build — CPU, motherboard, RAM, GPU, PSU, display, storage — goes in as one manifest. The engine walks physical and electrical rules in order: does the socket match, is the DDR generation supported, does the PCIe lane budget hold, does the transient-aware PSU check pass, and can the peripherals actually be cabled. Each rule emits a pass, a note, or a warning rather than stopping at the first problem, so you see every constraint in one report.

* **Code Anchors:**
  * `src/compatibility_engine.py :: evaluate_build`
  * `src/compatibility_engine.py :: evaluate_default_build`
  * `src/compatibility_engine.py :: evaluate_preset_build`
  * `src/compatibility_engine.py :: load_components`
  * `src/server.py :: DatabaseHandler.do_POST`

## Multi-Tier Scraper & BD Retail Sync
Subsystem entry: `[SUBSYSTEM: Multi-Tier-Scraper-And-BD-Retail-Sync]`

* **Plain-English Walkthrough:** A target GPU list becomes a set of retailer search queries. Each fetch tries the lightest tier that works — stdlib `urllib` first, then `httpx` plus `selectolax`, then Scrapling when a site fights back. Extracted BDT prices are compared against the catalog and printed as a diff table; nothing is written until `--apply`, at which point the JSON catalog is updated and the SQLite copy is recompiled.

* **Code Anchors:**
  * `src/scrapers/base.py :: fetch_with_fallback`
  * `src/scrapers/base.py :: detect_installed_tiers`
  * `src/scrapers/base.py :: compute_record_diff`
  * `src/scrapers/bd_hardware.py :: parse_startech_results`
  * `src/scrapers/bd_hardware.py :: parse_ucc_results`
  * `src/scrapers/bd_hardware.py :: compute_live_price_sync`
  * `src/scrapers/adapters.py :: parse_bd_retail_html`

## Multi-Site Scraping Pipeline
Subsystem entry: `[SUBSYSTEM: Multi-Site-Scraping-Pipeline]`

* **Plain-English Walkthrough:** Hardware, game and model catalogs each get reconciled from three or more independent sources so one bad page cannot corrupt the record. When retailers disagree by more than 20% the record is flagged for SKU review instead of silently resolved, because a dual-fan card and a triple-fan OC card are not the same product. Only after schema validation does `--apply` write to disk.

* **Code Anchors:**
  * `src/scrapers/multi_site_components.py :: sync_multi_site_components`
  * `src/scrapers/multi_site_components.py :: reconcile_component_prices`
  * `src/scrapers/multi_site_components.py :: apply_catalog_update`
  * `src/scrapers/benchmark_ingest.py :: ingest_csv`
  * `src/scrapers/benchmark_ingest.py :: verify_benchmarks`
  * `src/scrapers/benchmark_ingest.py :: parse_ytdlp_metadata`
  * `src/scrapers/test_stack.py :: run_offline_self_test`
