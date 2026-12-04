# GitHub Repos, CI Health & Federation (Deep Dive)

> Deep-dive companion to `docs/ARCHITECTURE.md`. Owns the GitHub triage diagram, walkthroughs and `Code Anchors` for the `github` domain and the cross-domain SQLite hub.

## GitHub Repo Triage & CI Hub
Subsystem entry: `[SUBSYSTEM: GitHub-Repo-Triage-And-CI-Hub]`

* **Plain-English Walkthrough:** A bounded-concurrent scan calls `gh api` with a hard timeout, rate-limit/auth abort protection (preserving prior cache on partial failures), and writes only redacted, public-safe fields into `repos_public.json`, while the full picture including private repos, recent releases/tags, and local paths stays in gitignored cache files. Triage then buckets each repo by how recently it actually moved — comparing the newest commit against `pushed_at` so a settings bump cannot masquerade as activity. Local folders are validated and reconciled against the web view to surface deletions, dirty trees, local git tags, and ahead/behind drift, and the AI assistant talks to a loopback proxy that the backend owns, never the browser.

```mermaid
flowchart LR
    %% Color Definitions (Obsidian & GitHub compatible)
    classDef startNode fill:#1d4ed8,stroke:#1e3a8a,color:#ffffff
    classDef processNode fill:#0f766e,stroke:#115e59,color:#ffffff
    classDef dataNode fill:#15803d,stroke:#14532d,color:#ffffff
    classDef outNode fill:#6b21a8,stroke:#581c87,color:#ffffff

    GHCLI([GitHub API via gh CLI]):::startNode -->|async scan with progress lock| SCAN[scanner.py]:::processNode
    LOC([Local git roots]):::startNode -->|local_sync.py inspection| SYNC[Local vs web diff engine]:::processNode
    SCAN -->|full detail incl. private repos| LIVE[(live_cache.json and sync_state.json gitignored)]:::dataNode
    SYNC --> LIVE
    SCAN -->|redacted public fields| PUB[(repos_public.json committed)]:::dataNode
    PUB -->|compiled by db_export.py| SQL[(github.sqlite)]:::dataNode
    LIVE -->|falls back to repos_public.json| TRI[triage_repositories and doctor]:::processNode
    PUB --> TRI
    PROXY([CLIProxyAPI on 8317 plus Google OAuth]):::startNode -->|agent_proxy.py backend only| TRI
    TRI -->|GET and CSRF-guarded POST| UI([web/github/index.html and shared nav]):::outNode
    TRI -->|exporter.py plus AI report| RPT([Downloads Markdown audit report]):::outNode

    subgraph Legend["Legend (Color Guide)"]
        L1([Blue = GitHub API, Local Git and CLIProxyAPI]):::startNode
        L2[Teal = Scanner, Diff and Triage Engine]:::processNode
        L3[(Green = Public JSON, Gitignored State and SQLite)]:::dataNode
        L4([Purple = Safe-DOM Dashboard and Report]):::outNode
    end
```

* **Code Anchors:**
  * `src/github/scanner.py :: start_background_refresh`
  * `src/github/scanner.py :: refresh_single_repository`
  * `src/github/scanner.py :: get_last_gh_error`
  * `src/github/scanner.py :: triage_repositories`
  * `src/github/scanner.py :: write_public_snapshot`
  * `src/github/scanner.py :: redact_public_repos`
  * `src/github/scanner.py :: run_local_sync_check`
  * `src/github/local_sync.py :: validate_local_roots`
  * `src/github/local_sync.py :: scan_local_git_repos`
  * `src/github/local_sync.py :: reconcile_local_with_web`
  * `src/github/local_sync.py :: discover_default_roots`
  * `src/github/exporter.py :: export_markdown_report`
  * `src/github/exporter.py :: _format_ci_badge`
  * `src/agent_proxy.py :: discover_cliproxy_config`
  * `src/agent_proxy.py :: get_proxy_status`
  * `src/agent_proxy.py :: generate_github_ai_report`
  * `src/agent_proxy.py :: ask_cross_domain_agent`
  * `src/server.py :: _is_allowed_loopback_origin`
  * `web/github/index.html :: renderPrimerList`
  * `web/github/index.html :: inspectRepo`
  * `web/github/index.html :: checkServerCapabilities`

## Cross-Domain Federated Hub
Subsystem entry: `[SUBSYSTEM: Cross-Domain-Federated-Hub]`

* **Plain-English Walkthrough:** One in-memory SQLite connection attaches each compiled domain file that exists on disk and then installs the cross-domain views on top. Only `games` and `pc` are joined, because GPU tiers and frame rates genuinely belong together; `ai` is deliberately left out of any hardware view since cloud model pricing has nothing to do with local VRAM. Alias resolution happens before any file is opened, so `/api/domain/learning` finds `book` without a second lookup table.

* **Code Anchors:**
  * `src/db_hub.py :: open_federated_connection`
  * `src/db_hub.py :: resolve_domain_key`
  * `src/db_hub.py :: query_domain_health`
  * `src/db_hub.py :: query_games_by_gpu`
  * `src/db_hub.py :: query_cpu_gpu_combos`
  * `src/db_hub.py :: query_games_storage_summary`
  * `src/db_verify.py :: verify_domain`
  * `src/db_export.py :: init_domain_scaffold`
  * `src/db_export.py :: _write_meta_table`
  * `src/server.py :: load_domain_payload`
