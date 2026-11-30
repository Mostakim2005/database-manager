# Trap Mechanics & Remediation (Deep Dive)

> Deep-dive companion to `docs/DECISIONS_AND_TRAPS.md`. The main file keeps each trap's strict rule and protected anchors; this file explains why the trap exists, what it looked like in the wild, and how it was permanently fixed. Nothing here repeats a `### [TRAP: <Slug>]` header.

## String Suffix Context Window Parsing
Trap: `[TRAP: String-Suffix-Context-Window-Parsing]`

Upstream catalogs mix integer token counts (`128000`) with human shorthand (`'1M'` for large-context models, `'200k'` for others). `int('1M')` raises `ValueError: invalid literal for int() with base 10: '1M'`, which aborted a whole catalog import. The permanent fix is a single normalizer used everywhere:

```python
if s.endswith("M"): return int(float(s[:-1]) * 1_000_000)
if s.endswith("K"): return int(float(s[:-1]) * 1_000)
```

## Selectolax Lexbor Deprecation
Trap: `[TRAP: Selectolax-Lexbor-Deprecation-In-Python-3-13-Plus]`

`selectolax 1.0+` moved to the Lexbor engine and deprecated the Modest backend. `from selectolax.parser import HTMLParser` therefore emits deprecation noise and eventually fails on newer interpreters. Import `from selectolax.lexbor import LexborHTMLParser as HTMLParser` inside a `try/except ImportError` so an older install still works.

## Star Tech Price Span Concatenation
Trap: `[TRAP: Star-Tech-Price-Span-Concatenation]`

A discounted card renders `<span class="price-new">39,000৳</span><span class="price-old">50,000৳</span>` inside `.p-item-price`. Calling `.text()` on the container yields `"39,000৳50,000৳"`, and stripping non-digits produces values like `3900050000` or `39005000`. Read `.price-new` first, fall back to the container only when it is absent, and sanity-check the result against a plausible GPU range (roughly 10,000–250,000 BDT).

## SQLite Dict Parameter Binding
Trap: `[TRAP: SQLite-Dict-Parameter-Binding-Error]`

Nested catalog structures (`pricing`, `specs`) passed straight into `cursor.execute("INSERT … (?, ?)", (id, obj))` raise `sqlite3.ProgrammingError: Error binding parameter: type 'dict' is not supported`, because SQLite only stores scalars (`int`, `float`, `str`, `bytes`, `None`). Serialize with `json.dumps(obj)` or extract primitive fields before binding.

## Motherboard USB-C DP-Alt-Mode Absence
Trap: `[TRAP: Motherboard-USB-C-DP-Alt-Mode-Absence]`

Pen displays (XP-Pen Artist, Huion Kamvas) advertise single-cable USB-C video, but only when the host port routes DisplayPort lanes. Budget AM4 boards such as the MSI B450M PRO-VDH MAX expose USB 3.2 Gen 1 data only (5Gbps), so the display shows No Signal. Emit an advisory telling the user to use a 3-in-1 HDMI plus USB-A cable into the discrete GPU.

## SMR HDD Gaming IO Wait Freezes
Trap: `[TRAP: SMR-HDD-Gaming-IOWait-Freezes]`

Shingled drives overlap data tracks, so small writes trigger read-modify-write passes. During a Steam or Windows update, response times can spike past 2,000ms, producing severe stutter and asset pop-in in modern titles. Flag SMR models as secondary storage only and recommend NVMe or CMR media for game libraries.

## High TDP Transient Power Spikes
Trap: `[TRAP: High-TDP-Transient-Power-Spikes]`

The naive sum looks safe: a 263W card plus an 85W platform is 348W continuous, well under a 550W unit. In practice, scene transitions draw microsecond bursts up to 2.0x TDP (526W), so 526W plus the platform base reaches 611W and trips single-rail OCP, cutting power instantly. Always apply the class multipliers — under 180W: 1.35x, 180–250W: 1.65x, at or above 250W: 2.0x — and flag any card whose peak exceeds capacity.

## Effort Simulation Key Mismatch
Trap: `[TRAP: Effort-Simulation-Key-Mismatch]`

The data generator wrote `sim.multipliers.ultra` while the UI read `sim.multipliers.ultra_high`, so the delta lookup missed and roughly 130 matrix cells rendered `NaN`. Normalizing both spellings to one key, plus clamping the fallback delta, removed the whole class of failure.

## Binary Redirection Encoding In PowerShell
Trap: `[TRAP: Binary-Redirection-Encoding-In-Powershell]`

In Windows PowerShell 5.1, `curl.exe … > file.bin` and `Invoke-WebRequest … > file.bin` route the payload through text encoding, corrupting archives and images with UTF-16 or a BOM. Use `-OutFile` or `[System.IO.File]::WriteAllBytes()` instead.

## JavaScript Booleans In Python Dictionaries
Trap: `[TRAP: JavaScript-Booleans-In-Python-Dictionaries]`

Web APIs and JSON dumps use lowercase `true`, `false` and `null`. Pasting a raw fixture into `.py` source raises `NameError: name 'true' is not defined` at runtime. Either sanitize fixtures to `True` / `False` / `None`, or load them through `json.loads(r'''…''')`.

## Multi-Site Retailer Price Spread SKU Mismatch
Trap: `[TRAP: Multi-Site-Retailer-Price-Spread-SKU-Mismatch]`

One retailer lists a dual-fan budget card at ৳38,000 while another lists a triple-fan OC model at ৳49,000. Comparing by chip name alone yields a 29% spread and a false alert. Compute `price_spread_pct = ((max - min) / min) * 100`, flag above 20%, and keep each retailer's own price and SKU so a human can tell the difference.

## YouTube Description FPS Regex Noise
Trap: `[TRAP: YouTube-Description-FPS-Regex-Noise]`

Descriptions list test rigs as "16GB DDR4 3200MHz, Monitor: 144Hz". A loose `\d+\s*(fps|hz)` match captures 3200 or 144 as a frame rate. Restrict extraction to explicit benchmark chapter headings, or to lines that also contain `avg` and `1% low`.

## Int Object Has No Attribute Is Integer
Trap: `[TRAP: Int-Object-Has-No-Attribute-Is-Integer-Python-3-11]`

`int.is_integer()` exists on Python 3.12+, but CI runs 3.11 where only `float` has it, so `AttributeError: 'int' object has no attribute 'is_integer'` appeared in GitHub Actions only. Normalize the value through `float(val).is_integer()` or guard with an `isinstance` check first.

## Manga Jikan And JS Rendered Search Pages
Trap: `[TRAP: Manga-Jikan-And-JS-Rendered-Search-Pages]`

`api.jikan.moe` times out from this host (`WinError 10060`), `comix.to/browse?q=` is SPA and Cloudflare gated, and Viki/iQIYI answer HTTP 200 with no server-rendered results. The dangerous part is that a 200 looks like "no adaptation exists". Use `comix.to` XML sitemaps for canonical URLs, probe reachable sources (IMDb suggestion JSON, MyDramaList, YouTube, DuckDuckGo HTML) through the guarded fetch helper, and treat empty JS shells as inconclusive.

## Obsidian Manhua Vault Outlander Preservation
Trap: `[TRAP: Obsidian-Manhua-Vault-Outlander-Preservation]`

Obsidian markdown write-back (`sync_vault.py`) was retired after public titles were imported into `data/media/media_catalog.json`. The historic risk: copying private cloud-drive URLs out of the personal `### Outlander` note (in `Comic and Adaptation Catalog.md`, formerly `Manhua Links.md`) into the public catalog would leak personal links to GitHub. `Outlander` now lives as a clean `tv_series` record linked to public IMDb/JustWatch metadata.

## Schema JSON Range Bounds Must Be Arrays
Trap: `[TRAP: Schema-Json-Range-Bounds-Must-Be-Arrays]`

`db_verify.py` unpacks bounds with `lo, hi = bounds`. When the schema author writes `{"min": 0, "max": 5}` the unpack iterates the string keys and the numeric comparison fails with `TypeError: '<' not supported between instances of 'int' and 'str'`. Author every range as `[min, max]`, e.g. `"rating": [0, 5]`.

## GitHub Live Cache Private Repo Leak
Trap: `[TRAP: GitHub-Live-Cache-Private-Repo-Leak]`

A live `gh api` scan captures private repositories alongside public ones, including names, descriptions and commit messages. Copying the cache verbatim into tracked `data/github/` publishes all of it. Keep the live cache, sync state and local roots gitignored, read the live cache first with a fallback to the public snapshot, and filter out any record where `is_private` is true when regenerating the public file.

## GitHub Latest Run And Conclusion None
Trap: `[TRAP: GitHub-Latest-Run-And-Conclusion-None]`

`r.get("latest_run", {})` returns `None` — not `{}` — when the key exists with a `None` value, so chained access raises `AttributeError`; in-progress runs also carry `conclusion: None`, and `.upper()` on that crashes the exporter. Unwrap with `r.get("latest_run") or {}` and render the run status when the conclusion is `None`.

## Dataview Fork Push Timestamp Anomaly
Trap: `[TRAP: Dataview-Fork-Push-Timestamp-Anomaly]`

GitHub updates `pushed_at` when branch or settings metadata is touched, even if the last code commit is months old. Triaging on `pushed_at` alone filed the dormant `dataview-fork` under the 0–4 day bucket. Compare `recent_commits[0]["date"]` with `pushed_at`; when the commit is more than 14 days older than the push and older than 8 days overall, classify by commit age and set `stale_push_anomaly`.

## Steam Storesearch Sequel Ranking And Bundle Prices
Trap: `[TRAP: Steam-Storesearch-Sequel-Ranking-And-Bundle-Prices]`

`storesearch` ranks newer sequels above exact matches — *Ghostrunner 2* ahead of *Ghostrunner* — so `items[0]` resolves the wrong game. Meanwhile delisted and bundled apps (*Hitman: Sniper Challenge*, *Metro: Last Light Complete Edition*, *GTA V Legacy*) omit `price_overview`, which naive code reads as `$0` free-to-play. Match normalized exact titles (or pin AppIDs), check `is_free` together with Free To Play genre tags before trusting `$0`, and fall back to SteamSpy when `appdetails` returns `success: false`.

## Gradient Heading Fill Inheritance And HTML Mojibake
Trap: `[TRAP: Gradient-Heading-Fill-Inheritance-And-HTML-Mojibake]`

`-webkit-text-fill-color: transparent` inherits into descendant spans, so status pills nested inside a gradient `<h1>` render as blank boxes. Separately, missing `; charset=utf-8` MIME headers or a legacy Windows-1252 write double-encode UTF-8 into sequences like `ðŸ` and `â€”`. Apply gradient fills only to a text-only inline wrapper that is a sibling of any badge, and always emit UTF-8 without BOM rather than round-tripping HTML through PowerShell strings.

## Stale Server Process Masking New Async Endpoints
Trap: `[TRAP: Stale-Server-Process-Masking-New-Async-Endpoints]`

Static files reload the moment you press F5, but the running in-memory `HTTPServer` keeps whatever route handlers it started with. A new async endpoint therefore 404s until the process restarts, which reads like a broken feature rather than a stale process. Expose `server_build` and capabilities on `/api/status`, paint the progress card before awaiting the request, and show an explicit stale-server banner on 404 or a missing capability.

## IMDb Title WAF And MangaUpdates Ambiguous NSFW Similarity
Trap: `[TRAP: IMDb-Title-WAF-And-MangaUpdates-Ambiguous-NSFW-Similarity]`

`www.imdb.com/title/*` answers HTTP 202 with a roughly 1,997-byte AWS WAF shell, so scraping it yields nothing. On the other side, a token overlap as low as `0.45` against MangaUpdates attaches wrong posters and false `nsfw: true` flags to short titles such as *Innocent* or *Rise of Heroes*. Query the IMDb suggestion JSON endpoint instead, enforce at least `0.72` similarity, prefer AniList for comics, require `>= 0.9` similarity or an explicit `Hentai`/`Smut` tag before trusting an adult flag, and route Chinese donghua and fan motion to Bangumi and YouTube thumbnails so unrelated live-action photos never land on those cards.

## Stale Static Iframe Cache On Local HTTPServer
Trap: `[TRAP: Stale-Static-Iframe-Cache-On-Local-HTTPServer]`

`http.server.SimpleHTTPRequestHandler` sends `Last-Modified` but no `Cache-Control`, so a portal iframe keeps its previously loaded HTML and JS even after the server restarts and `/api/status` reports new counts. Emit `Cache-Control: no-store, no-cache, must-revalidate` for `.html`, `.js`, `.css` and `/api/*` in `end_headers()`, and append `?v=<server_build>` to iframe `src` URLs.

## Chart Canvas Destruction
Trap: `[TRAP: Chart-Canvas-Destruction]` — archived Obsidian plugin scope

The archived hardware planner re-rendered its PSU and benchmark charts on every settings change. Creating a second Chart.js instance on a canvas that already holds one leaves a ghost chart and a growing memory footprint, because the old instance still owns the context. Call `.destroy()` on the existing instance before constructing a replacement.

## Single Rail 12V Transient Overshoot
Trap: `[TRAP: Single-Rail-12V-Transient-Overshoot]` — archived Obsidian plugin scope

The archived planner's guardrail exists because a Zen 3 CPU plus a high-draw GPU can transiently overshoot a 550W single-rail budget even when the static wattage sum fits comfortably. Bypassing that ceiling to "make a build validate" produces advice that trips real hardware, which is exactly the failure the plugin was written to prevent.
