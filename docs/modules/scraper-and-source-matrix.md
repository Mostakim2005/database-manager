# Scraper Tiers & Source Matrix (Deep Dive)

> Reference companion to `docs/ARCHITECTURE.md`. Explains which scraping tier each source deserves, why the tiers fall back the way they do, and how to run them safely. Replaces the retired `docs/guides/SCRAPER_AND_MULTIDB_GUIDE.md`.

## 1. Multi-Tier Fetching Strategy

`src/scrapers/base.py :: fetch_with_fallback` routes each target through the lightest tier that succeeds and steps down only when blocked (HTTP 403/429, a JS challenge, or an empty DOM). Core server, export, verify and hub code never import these extras.

| Tier | Stack & License | When to Use | Fallback Trigger |
| :--- | :--- | :--- | :--- |
| **Tier 0 — Official JSON API** | Python stdlib `urllib.request` (zero deps) | Direct JSON endpoints: OpenRouter, Models.dev, Steam Store API, Hugging Face Hub. | Rate limit or endpoint removed. |
| **Tier 1 — Fast Static HTML** | [httpx](https://github.com/encode/httpx) (BSD-3) + [selectolax](https://github.com/rushter/selectolax) (MIT) | Server-rendered retail and spec pages: Star Tech, Ryans, UCC, TechPowerUp, Notebookcheck. Roughly 10–50x faster than a headless browser. | Cloudflare challenge, 403, or a JS-rendered price container. |
| **Tier 2 — Adaptive Stealth Fetcher** | [Scrapling](https://github.com/d4vinci/Scrapling) (BSD-3-Clause) | Anti-bot protected sites with rotating DOM classes or Cloudflare Turnstile: Bikroy, PCPartPicker, Artificial Analysis, eBay sold listings. | Multi-step interactive filters or SPA state. |
| **Tier 3 — Full Browser / LLM Crawler** | [Playwright for Python](https://github.com/microsoft/playwright-python) (Apache 2.0) / [Crawl4AI](https://github.com/unclecode/crawl4AI) (Apache 2.0) | Heavy SPAs, infinite-scroll leaderboards, unstructured benchmark writeups needing clean Markdown or JSON. | Login wall or anti-automation ToS. |
| **Tier 4 — Media & Human-Assisted Import** | [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense) + offline paste parsing | YouTube FPS benchmark videos (Avg / 1% low / 0.1% low for the Ryzen 5 5600GT plus a given GPU), and Facebook Group secondhand BD listings. | Manual review through the dry-run diff. |

**Hard rule for Tier 4 social sources:** never automate a logged-in Facebook account. Copy posts into a text file and parse them offline with `src/scrapers/adapters.py :: parse_facebook_group_posts`.

## 2. Source Matrix Per Domain

### PC Hardware & Pricing
| Data Type | Source | Primary Tier | Fallback | Notes |
| :--- | :--- | :--- | :--- | :--- |
| BD retail BDT prices | Star Tech, Ryans Computers, UCC BD | Tier 1 | Tier 2 (Scrapling) | Server-rendered product cards; `src/scrapers/adapters.py :: parse_bd_retail_html` extracts price and stock. Read `.price-new` before the price container. |
| BD secondhand BDT prices | Bikroy | Tier 2 | Tier 3 (Playwright) | Dynamic listing pages; filter by category plus GPU keyword. |
| BD used-GPU social listings | PC Builders BD groups | Tier 4 (paste) | — | Offline text parse only; never a logged-in browser session. |
| US new and used USD prices | PCPartPicker, eBay sold listings | Tier 2 | Tier 3 | Track `price_usd_new` / `price_usd_used` alongside BDT. |
| GPU specs, TDP, transient behaviour | TechPowerUp GPU database | Tier 1 | Tier 2 | Authoritative TDP, VRAM, bus width and release date. |

### PC Games
| Data Type | Source | Primary Tier | Fallback | Notes |
| :--- | :--- | :--- | :--- | :--- |
| Specs and store price | Steam Store API (`appdetails`) | Tier 0 | Tier 1 | Parse `pc_requirements.minimum` / `recommended` HTML snippets; match exact titles before trusting search rank. |
| Engine, DRM, streaming notes | PCGamingWiki Cargo API | Tier 0 | Tier 1 | Polite rate limit (about 5 req/s) with a custom User-Agent. |
| Structured FPS tables | Notebookcheck, TechPowerUp benchmarks | Tier 1 | Tier 2 | Low/Med/High/Ultra at 1080p and 1440p go into `data/games/benchmarks.csv`. |
| Exact 1% / 0.1% low FPS | YouTube benchmark channels via yt-dlp | Tier 4 | Manual entry | Use `--write-auto-sub --skip-download`; parse chapters, never a bare number-plus-unit match. |

### AI Models
| Data Type | Source | Primary Tier | Fallback | Notes |
| :--- | :--- | :--- | :--- | :--- |
| Catalog and token pricing | OpenRouter API, Models.dev | Tier 0 | — | Dual-source concordance on pricing and context length. |
| Intelligence and speed index | Artificial Analysis leaderboard | Tier 2 | Tier 3 (Crawl4AI) | Hydrated tables; extract AA Intelligence, Coding and STEM scores. |
| Human-voted ELO | Arena leaderboard / Hugging Face Space | Tier 0 (HF dataset) | Tier 3 | Pull the underlying JSON/CSV before falling back to DOM scraping. |
| Open-weights parameter info | Hugging Face Hub API | Tier 0 | — | Feeds the open-weights classification axis. |

### Media
| Data Type | Source | Primary Tier | Fallback | Notes |
| :--- | :--- | :--- | :--- | :--- |
| Canonical series URLs | `comix.to` XML sitemaps | Tier 1 | — | `src/media/crawler.py :: fetch_sitemaps` then `src/media/indexer.py :: build_index`. |
| Anime / manga metadata and posters | AniList GraphQL | Tier 0 | — | Preferred over MangaUpdates for comics. |
| Live-action and non-donghua titles | IMDb suggestion JSON, TVmaze, Wikipedia REST | Tier 0 | — | Never scrape `www.imdb.com/title/`; it returns a WAF shell. |
| Chinese donghua and fan motion | Bangumi, YouTube thumbnails | Tier 1 | — | Prevents unrelated live-action photos on donghua cards. |

## 3. Running Scrapers Safely

```bash
# Offline self-test: built-in parser fixtures plus installed-tier report.
python src/scrapers/test_stack.py

# Live tier probe without writing anything.
python src/scrapers/test_stack.py --live --dry-run

# BD retail price diff, then opt-in apply.
python src/scrapers/bd_hardware.py --dry-run
python src/scrapers/bd_hardware.py

# Game benchmark CSV ingest and verification.
python src/scrapers/benchmark_ingest.py --verify
```

Always read the `--dry-run` diff (`+ added`, `~ changed`, `- removed`) before persisting, and recompile afterwards with `python src/db_export.py` so the per-domain SQLite files match the JSON catalogs.

## 4. Database Layout After Compilation

Each registered domain owns a folder with its JSON catalog, its `schema.json` contract, and its compiled `.sqlite`:

```text
data/
├── registry.json                 # groups, display_name, aliases, cross_domain_views
├── database.sqlite               # consolidated build (gitignored)
├── pc/        pc.json, schema.json, pc.sqlite
├── games/     games.json, benchmarks.csv, taxonomy.json, schema.json, games.sqlite
├── ai/        models_master.json, taxonomy.json, schema.json, ai.sqlite
├── media/     media_catalog.json, schema.json, media.sqlite, sitemaps/ (gitignored XML)
├── book/      books.json, schema.json, book.sqlite, local_library.json (gitignored)
├── phone/     phones.json, schema.json, phone.sqlite
└── github/    repos_public.json, schema.json, github.sqlite, live_cache.json (gitignored)
```

The four real cross-domain views live in `data/registry.json :: cross_domain_views`: `v_games_by_gpu`, `v_cpu_gpu_combos`, `v_game_benchmarks_with_pc` and `v_domain_health`. `ai` participates only in the health view, because cloud model pricing is deliberately decoupled from local VRAM.

## 5. Scaffolding A New Domain

```bash
python src/db_export.py --init-domain laptops
```

This creates `data/laptops/laptops.json` and `data/laptops/schema.json` and registers the domain. Then: author the contract (using `[min, max]` arrays for `ranges`), add records or a scraper adapter, verify with `python src/db_verify.py --domain laptops`, and compile with `python src/db_export.py`.

Optional exploration tools over the compiled files (never required by the app): [Datasette](https://github.com/simonw/datasette) (Apache 2.0), [sqlite-utils](https://github.com/simonw/sqlite-utils) (Apache 2.0) and [DuckDB](https://duckdb.org/) (MIT) can each open the per-domain `.sqlite` files directly.
