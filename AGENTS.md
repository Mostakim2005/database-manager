# Project Operating Instructions (`AGENTS.md`)
> Inherits universal operating rules, tool routing, security boundaries, and delivery workflow from global `AGENTS.md`. Do not duplicate those rules here.

## 1. Run & Recover
- **Health & Diagnostics:** `.\doctor.bat` (or `.\doctor.bat --smoke` / `.\doctor.bat --json`; full guide in `docs/RUNBOOK.md`)
- **Start local server (`:8770`):** `start-server.bat` (or `python src/server.py`)
- **CLI smoke test:** `run-cli.bat` (or `python src/server.py --cli`)
- **Compile & verify SQLite:** `python src/db_export.py` then `python src/db_export.py --verify`
- **Real Benchmarks (Multi-Batch):** `py src/scrapers/real_benchmark_collector.py --status | --download-datasets | --next-batch | --batch <K> | --offline-datasets` (reuses one-time cache in `%LOCALAPPDATA%\SharedLibraries\benchmark-datasets\`)
- **Smoke check:** `python scripts/validate-repo.py` and `python -m unittest discover -s tests -q`.
- **Doc Impact Check:** `python "%USERPROFILE%\.agent-framework\skills\repo-sync\scripts\doc_graph.py" impact --git-diff .`

## 2. Repository Identity & Stack
- **Project Name:** Database Manager
- **Verification Mode:** `GitHub-First (Remote Configured)` — `https://github.com/Mostakim2005/database-manager`
- **Runtime / Stack:** Python 3.10+ (core stdlib only; optional scrapers in `requirements-scrapers.txt`), `http.server` + vanilla HTML5/CSS3/ES6 safe-DOM dashboards + SQLite 3.
- **Target OS / Output:** Cross-platform local portal on `http://127.0.0.1:8770`, terminal CLI, Windows launchers `start-server.bat` / `run-cli.bat`.
- **Shared Libraries & Local Ports:** Portal `8770`; CLIProxyAPI `127.0.0.1:8317` (via backend proxy only); shared media datasets in `%LOCALAPPDATA%\SharedLibraries\media-mappings\`; `media-lookup.exe` in `~/.local/bin/`.

## 3. Verification & Build Commands
*(Mirrored in `.github/workflows/ci.yml` and `local-ci.ps1`.)*
- **Syntax & Schema:** `python -m py_compile ...` across `src/` modules and JSON parse across `data/*/*.json`.
- **SQLite Build & Verify:** `python src/db_export.py && python src/db_export.py --verify && python src/db_verify.py`
- **Domain CLIs:** `python src/server.py --cli`, `python src/compatibility_engine.py --demo`, `python src/catalog_classifier.py --games|--ai|--media|--github`, `python src/media/cli.py --verify --json`, `python src/github/cli.py --verify --json`, `python src/scrapers/benchmark_ingest.py --verify`, `python src/scrapers/real_benchmark_collector.py --status`, `python src/scrapers/tga_ingest.py --offline --dry-run`, `python src/scrapers/steam_deal_radar.py --offline --dry-run`, `python src/ai_explorer.py --pareto`.
- **Unit Tests:** `python -m unittest discover -s tests -v`
- **Local Verification Runner:** `powershell -NoProfile -ExecutionPolicy Bypass -File .\local-ci.ps1`
- **Structure & Doc Parity:** `python scripts/validate-repo.py`.

## 4. Repository Layout
- `data/` — domain JSON catalogs (`pc`, `games`, `ai`, `media`, `book`, `phone`, `github`) + `data/registry.json` (`*.sqlite` gitignored). Game benchmarks must fill all 8 GPUs in `data/games/taxonomy.json :: benchmark_gpu_ladder` paired with `AMD Ryzen 5 5600GT`.
- `web/` — `web/index.html` portal + safe-DOM domain dashboards (`web/{pc,games,ai,media,book,phone,github}/`) + `web/shared/nav.js`.
- `src/` — `server.py`, `db_export.py`, `db_hub.py`, `db_verify.py`, `compatibility_engine.py`, `catalog_classifier.py`, `agent_proxy.py`, `book_sync.py`, `ai_explorer.py`, plus `media/`, `github/`, `scrapers/`.
- `tests/` — `unittest` suites (`test_database_manager.py`, `test_multidb_and_scrapers.py`, `test_compatibility_and_classifiers.py`, `test_github_domain.py`).
- `scripts/` — `validate-repo.py`, `report-ci-failure.py`.
- `tools/` — `media-lookup-cli/` (Go CLI) and legacy `doc_parity_check.py`.
- `docs/` — Plain Markdown documentation (`PRODUCT.md`, `ARCHITECTURE.md`, `DECISIONS_AND_TRAPS.md`, `modules/`).
- `preview/` — On-demand HTML visual previews only (never inside `docs/`).

## 5. Critical Trap Warnings
*(Full rationale and code anchors live in `docs/DECISIONS_AND_TRAPS.md` and `docs/modules/traps-detail.md`.)*
- **String Suffix Context Window Parsing:** Route `'1M'` / `'200k'` suffixes through `parse_context_window`; never call raw `int()`.
- **Selectolax Lexbor Deprecation:** Import `selectolax.lexbor.LexborHTMLParser`, never deprecated `parser.HTMLParser`.
- **Star Tech Price Span Concatenation:** Read `.price-new` before `.p-item-price`.
- **SQLite Dict Parameter Binding:** `json.dumps()` nested objects before SQLite parameter binding.
- **Motherboard USB-C DP Alt-Mode Absence:** Drawing pens need 3-in-1 HDMI + USB on budget AM4 boards.
- **SMR HDD Gaming IOWait Freezes:** Never recommend SMR drives for game libraries.
- **High-TDP Transient Power Spikes:** Apply 1.35x / 1.65x / 2.0x transient multipliers for 550W PSU sizing.
- **Effort Simulation Key Mismatch:** Normalize `ultra` vs `ultra_high` effort keys.
- **Binary Redirection in PowerShell:** Use `-OutFile` / `WriteAllBytes`; `>` corrupts binary downloads.
- **JavaScript Booleans in Python Dicts:** Sanitize pasted JSON `true`/`false`/`null` or use `json.loads`.
- **Multi-Site Price Spread SKU Mismatch:** Flag >20% spreads as `spread_alert` for SKU review.
- **YouTube Description FPS Regex Noise:** Restrict FPS extraction to benchmark chapters / `avg` / `1% low` (`144Hz` is not FPS).
- **Int Object Has No Attribute `is_integer`:** Call `.is_integer()` only on floats (CI runs Python 3.11).
- **Manga Jikan & JS-Rendered Search Pages:** Treat empty HTTP 200 on Jikan/Viki/iQIYI as inconclusive.
- **Obsidian Manhua Vault Outlander Preservation:** Never commit private MEGA links; keep `Outlander` as a clean `tv_series` record.
- **Schema JSON Range Bounds:** Author `ranges` as `[min, max]` arrays; `{min, max}` objects crash `db_verify.py`.
- **GitHub Live Cache Private Repo Leak:** Keep `live_cache.json` gitignored and filter `is_private` out of `repos_public.json`.
- **GitHub Latest Run Conclusion None:** Unwrap with `r.get("latest_run") or {}` and handle `None`.
- **Dataview Fork Push Timestamp Anomaly:** Compare HEAD commit date to `pushed_at` on forks.
- **Steam Storesearch Sequel Ranking & Bundles:** Match exact titles before `items[0]`, and never read missing `price_overview` as free.
- **Gradient Heading Fill & HTML Mojibake:** Put gradient fills on a text-only span sibling; keep `; charset=utf-8` and UTF-8 no-BOM.
- **Stale Server Process Masking Endpoints:** Restart `server.py` after route edits.
- **IMDb Title WAF & MangaUpdates Similarity:** Use IMDb suggestion JSON and gate NSFW flags behind strict similarity.
- **Stale Static Iframe Cache:** Emit `Cache-Control: no-store` and `?v=<server_build>`.
- **Chart Canvas Destruction & Single-Rail 12V Transient:** Call `.destroy()` on Chart.js re-instantiation; enforce 550W single-rail transient ceiling.
- **Deal Radar Appdetails Rate Limit & Public Repo Privacy:** Cache `appdetails` in `deals_cache.sqlite`, keep `ignore_ccu_decay` on single-player profiles, and never commit `friends_local.json` / `deals_live_cache.json` / `seen_deals.json` / `owned_by`.

<!-- gitnexus:start -->
# GitNexus — Code Intelligence

This project is indexed by GitNexus as **database-manager** (1629 symbols, 3620 relationships, 136 execution flows).

> Index stale? Run `node .gitnexus/run.cjs analyze --index-only` from the project root — it auto-selects an available runner. No `.gitnexus/run.cjs` yet? Bootstrap with `npx`, `bunx`, or `pnpm dlx` — e.g. `bunx gitnexus@latest analyze` (npm 11 npx crash; #1939).

## Always Do

- **MUST run impact before editing.** Use `impact({target: "symbolName", direction: "upstream"})` or `node .gitnexus/run.cjs impact "symbolName" --direction upstream --repo .`; report callers, processes, and risk. Never substitute grep for graph analysis.
- **MUST analyze graph changes before committing.** Use `detect_changes({scope: "all"})` (MCP) or `node .gitnexus/run.cjs detect-changes --scope all --repo .` (CLI fallback). `partial: true` or `truncated: true` is not a clean check — a zero means unseen, not unaffected; re-run it. For regression review: `detect_changes({scope: "compare", base_ref: "main"})` or `node .gitnexus/run.cjs detect-changes --scope compare --base-ref "main" --repo .`.
- MUST warn on HIGH/CRITICAL `risk` pre-edit; never use `riskSharedAxes` to waive a HIGH/CRITICAL `risk` warning. Compare File/symbol: MCP File omits axes; Graph-RAG expands File.
- **MUST treat `risk: UNKNOWN` as unresolved, not as low.** An empty caller set is not evidence the symbol is unused — it can also mean the callers are not resolvable by the index (plain-object property access, dynamic dispatch, cross-language calls). `impact` pairs `UNKNOWN` with a `riskNote` saying so. Confirm with a text search before treating the symbol as safe to change or delete; do not proceed on the strength of a zero.
- **MUST use `query({search_query: "concept"})` for concepts/flows, `context({name: "symbolName"})` for a named symbol, or `impact` for blast radius, on read-only callers, dependencies, imports, or execution flow.** Graph first; text search only for empty/`UNKNOWN`/literals.
- For security review, `explain({target: "fileOrSymbol"})` lists taint findings (source→sink flows; needs `analyze --pdg`).

## Never Do

- NEVER edit a function, class, or method before MCP/CLI impact analysis.
- NEVER ignore HIGH or CRITICAL risk warnings from impact analysis, and never read `UNKNOWN` as an all-clear — it means the walk could not answer, which is the one verdict that requires confirming by other means.
- NEVER rename symbols with find-and-replace — use `rename` which understands the call graph.
- NEVER commit before MCP/CLI graph change analysis.

## Resources

| Resource | Use for |
| --- | --- |
| `gitnexus://repo/database-manager/context` | Codebase overview, check index freshness |
| `gitnexus://repo/database-manager/clusters` | All functional areas |
| `gitnexus://repo/database-manager/processes` | All execution flows |
| `gitnexus://repo/database-manager/process/{name}` | Step-by-step execution trace |

## CLI

| Task | Read this skill file |
| --- | --- |
| Understand architecture / "How does X work?" | `.claude/skills/gitnexus-exploring/SKILL.md` |
| Blast radius / "What breaks if I change X?" | `.claude/skills/gitnexus-impact-analysis/SKILL.md` |
| Trace bugs / "Why is X failing?" | `.claude/skills/gitnexus-debugging/SKILL.md` |
| Rename / extract / split / refactor | `.claude/skills/gitnexus-refactoring/SKILL.md` |
| Tools, resources, schema reference | `.claude/skills/gitnexus-guide/SKILL.md` |
| Index, status, clean, wiki CLI commands | `.claude/skills/gitnexus-cli/SKILL.md` |

<!-- gitnexus:end -->
