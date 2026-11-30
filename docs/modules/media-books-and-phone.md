# Media, Books & Phones (Deep Dive)

> Deep-dive companion to `docs/ARCHITECTURE.md`. Owns the media pipeline diagram, walkthroughs and `Code Anchors` for the `media`, `book` and `phone` domains.

## Media Catalog & Adaptation Pipeline
Subsystem entry: `[SUBSYSTEM: Media-Catalog-And-Adaptation-Pipeline]`

* **Plain-English Walkthrough:** A title enters as one franchise and is expanded into tiers — a text source, a visual comic, then motion entries for anime, donghua, movies and TV — all sharing a `franchise_id` and `parent_id` chain. Metadata and posters are pulled from public APIs, with posters downloaded once into gitignored local storage and served through a cache route so GitHub never carries the image weight. Refreshes run in the background, and link health is checked separately so a dead official link never blocks a refresh.

```mermaid
flowchart LR
    %% Color Definitions (Obsidian & GitHub compatible)
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef dataNode fill:#15803d,stroke:#14532d,color:#ffffff
    classDef outNode fill:#6b21a8,stroke:#581c87,color:#ffffff

    S1([AniList, MangaUpdates, IMDb suggestion, TVmaze, sitemaps]):::startNode -->|crawler and poster cache queries| P1[franchise_builder and adaptation_refresh]:::processNode
    P1 -->|writes enriched tiers| M1[(data/media/media_catalog.json)]:::dataNode
    P1 -->|downloads images once| C1[(data/media/poster_cache gitignored)]:::dataNode
    M1 -->|compiled by db_export.py| M2[(data/media/media.sqlite)]:::dataNode
    M1 -->|/api/media and /api/media/status| UI1([web/media/index.html matrix and Reddit tree]):::outNode
    C1 -->|/api/media/poster| UI1

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = Public APIs and Sitemaps]):::startNode
        L2[Teal = Enrichment and Refresh Pipeline]:::processNode
        L3[(Green = Catalog JSON, SQLite and Poster Cache)]:::dataNode
        L4([Purple = Matrix, Tree and Dialog UI]):::outNode
    end
```

* **Code Anchors:**
  * `src/media/franchise_builder.py :: build_multi_tier_catalog`
  * `src/media/franchise_builder.py :: enrich_single_franchise`
  * `src/media/franchise_builder.py :: enrich_catalog_metadata`
  * `src/media/mappings.py :: resolve_cross_ids`
  * `src/media/mappings.py :: discover_new_adaptations`
  * `src/media/mappings.py :: compute_title_similarity`
  * `src/media/poster_cache.py :: download_poster_to_cache`
  * `src/media/poster_cache.py :: get_cached_poster_bytes`
  * `src/media/poster_cache.py :: query_imdb_suggestion`
  * `src/media/poster_cache.py :: query_mangaupdates`
  * `src/media/adaptation_refresh.py :: start_background_media_refresh`
  * `src/media/adaptation_refresh.py :: update_media_entry_status`
  * `src/media/adaptation_refresh.py :: inspect_catalog_doctor`
  * `src/media/link_health.py :: audit_catalog_links_offline`
  * `src/media/link_health.py :: check_catalog_links_live`
  * `src/media/crawler.py :: fetch_sitemaps`
  * `src/media/indexer.py :: build_index`
  * `src/media/matcher.py :: resolve_title_url`
  * `web/media/index.html :: renderMatrixView`
  * `web/media/index.html :: renderRedditTreeView`

## Book & Phone Catalog Domains
Subsystem entry: `[SUBSYSTEM: Book-And-Phone-Catalog-Domains]`

* **Plain-English Walkthrough:** For books, curated records are merged with a sanitized snapshot of the local Alexandria library: the committed `books.json` carries titles, subjects and identifiers, while Windows file paths and pre-indexed EPUB cover offsets stay in a gitignored `local_library.json`. The server then serves covers either from the extracted EPUB bytes or from Open Library. The phone domain is simpler and follows the same shape — one committed catalog, one schema contract, one safe-DOM dashboard with vector fallbacks when a device photo is missing.

* **Code Anchors:**
  * `src/book_sync.py :: sync_alexandria_library`
  * `src/book_sync.py :: load_merged_book_payload`
  * `src/book_sync.py :: find_epub_cover_member`
  * `src/book_sync.py :: get_book_cover_bytes`
  * `src/book_sync.py :: open_local_book_file`
  * `src/db_export.py :: create_book_schema`
  * `src/db_export.py :: export_books`
  * `src/db_export.py :: create_phone_schema`
  * `src/db_export.py :: export_phones`
  * `web/book/index.html :: createCoverElement`
  * `web/book/index.html :: openBookModal`
  * `web/phone/index.html :: createPhoneCoverBox`
  * `web/phone/index.html :: makeSupportBlock`
