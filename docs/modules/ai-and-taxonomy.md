# AI Models & Taxonomy (Deep Dive)

> Deep-dive companion to `docs/ARCHITECTURE.md`. Owns the AI matrix diagram, walkthroughs and `Code Anchors` for the `ai` domain.

## AI Model Matrix Pipeline
Subsystem entry: `[SUBSYSTEM: AI-Model-Matrix-Pipeline]`

* **Plain-English Walkthrough:** Three live sources are fetched in one pass — OpenRouter for pricing (input, output, cache read, cache write) and context, Models.dev for capabilities, Artificial Analysis RSC payloads for concrete per-effort variants (`low`, `medium`, `high`, `xhigh`, `max`, `non-reasoning` with intelligence index, cost/task, time/task, speed, latency). They are reconciled with `data/ai/manual_overrides.json`, legacy generations are pruned so only strict current-gen entries survive, and the merged result is written to `data/ai/models_master.json` and compiled into `ai.sqlite` (`ai_models` + `ai_model_variants`). The dashboard (`web/ai/index.html`), Gemini 4 Matrix (`web/ai/viewers/gemini4_matrix.html`), and reusable Effort Explorer Shell (`web/ai/viewers/model_explorer_shell.html` / `src/ai_explorer.py`) hydrate directly from `/api/ai` (`models_master.json`) or injected snapshots with zero duplicate JSON files. Operator guide: `docs/modules/ai-runbook.md`.

```mermaid
flowchart LR
    %% Color Definitions (Obsidian & GitHub compatible)
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef dataNode fill:#15803d,stroke:#14532d,color:#ffffff

    A1([Live sources: OpenRouter, Models.dev, Artificial Analysis]):::startNode -->|multi_site_ai.py tri-source reconcile| A2[Current-gen normalizer and effort builder]:::processNode
    A2 -->|writes and compiles| A3[(data/ai/models_master.json plus ai.sqlite)]:::dataNode
    A3 -->|GET /api/ai and POST /api/ai/refresh| A4[web/ai/index.html live UI]:::processNode
    A4 -->|renders| A5([Provider-grouped matrix, collapsible sections, Pareto labels]):::startNode

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = External Sources and UI]):::startNode
        L2[Teal = Reconcile and Normalize Logic]:::processNode
        L3[(Green = Model Catalog and SQLite)]:::dataNode
    end
```

* **Code Anchors:**
  * `src/scrapers/multi_site_ai.py :: sync_multi_site_ai`
  * `src/scrapers/multi_site_ai.py :: parse_aa_rsc_variants`
  * `src/scrapers/multi_site_ai.py :: parse_aa_leaderboard`
  * `src/scrapers/multi_site_ai.py :: apply_manual_overrides`
  * `src/scrapers/multi_site_ai.py :: start_background_ai_refresh`
  * `src/scrapers/multi_site_ai.py :: apply_ai_update`
  * `src/scrapers/multi_site_ai.py :: _build_effort_simulation`
  * `src/ai_explorer.py :: flatten_variants`
  * `src/ai_explorer.py :: enrich_comparisons`
  * `src/ai_explorer.py :: render_standalone_html`
  * `src/db_export.py :: parse_context_window`
  * `src/db_export.py :: export_ai_models`
  * `web/ai/index.html :: MatrixTable`
  * `web/ai/index.html :: normalizeEffortKey`
  * `web/ai/index.html :: aiScatterLabelsPlugin`
  * `web/ai/viewers/gemini4_matrix.html :: loadCatalog`
  * `web/ai/viewers/model_explorer_shell.html :: flattenFromModels`
  * `data/ai/models_master.json :: aa_effort_benchmarks`

## Multi-Axis Catalog Taxonomy
Subsystem entry: `[SUBSYSTEM: Multi-Axis-Catalog-Taxonomy-Engine]`

* **Plain-English Walkthrough:** Instead of one flat tag per record, classification reads declarative rules from `data/ai/taxonomy.json` and `data/games/taxonomy.json` and assigns several axes at once. An AI model gets an origin tier (Chinese open-weights versus Western frontier) alongside its capability band; a game gets pacing, perspective and strategy tier. Because the rules are data, adding a new axis is a JSON edit plus a classifier pass, not a schema migration.

* **Code Anchors:**
  * `src/catalog_classifier.py :: classify_ai_model`
  * `src/catalog_classifier.py :: classify_ai_catalog`
  * `src/catalog_classifier.py :: classify_game`
  * `src/catalog_classifier.py :: classify_games_catalog`
  * `src/catalog_classifier.py :: classify_media_entry`
  * `src/catalog_classifier.py :: classify_github_catalog`
  * `data/ai/taxonomy.json :: chinese_labs`
