# Database Manager Operations Runbook (`docs/RUNBOOK.md`)

Operational guide for humans and non-frontier models (AA Index 30–35) to operate, verify, and run GitHub repository release/status audits via **Database Manager**.

## 1. Quickstart Commands
- **Health & Diagnostics:** `.\doctor.bat` (or `.\doctor.bat --json` / `.\doctor.bat --smoke`)
- **Start Local Portal (`:8770`):** `.\start-server.bat` (or `python src/server.py`)
- **CLI Smoke Test:** `.\run-cli.bat` (or `python src/server.py --cli`)
- **Rebuild & Verify SQLite:** `python src/db_export.py` then `python src/db_export.py --verify`

## 2. GitHub Domain Operations & Release Audit Playbook
Use these exact 1-line commands to inspect all local + GitHub repositories, unreleased commits since the last tag/release, CI health, and fork drift:

| Goal | Exact Command |
| :--- | :--- |
| **List repos with unreleased commits (live refresh)** | `python src/github/cli.py --refresh --releases` |
| **Machine-readable release audit (all repos)** | `python src/github/cli.py --refresh --releases --min-unreleased 0 --json` |
| **Full GitHub + CI + fork + local sync doctor** | `python src/github/cli.py --refresh --doctor --json` |
| **Reconcile local git repos vs. GitHub web only** | `python src/github/cli.py --check-local --json` |
| **Export Markdown GitHub activity report to `Downloads\`** | `python src/github/cli.py --export` |
| **Refresh redacted public snapshot (`repos_public.json`)** | `python src/github/cli.py --refresh --update-public` |

### Repeatable Weak-Model Release Audit Procedure
```text
1. Run: python src/github/cli.py --refresh --releases --json
2. Read `release_candidates` (sorted by `unreleased_commits_count` descending).
3. Flag any repo with `ci_conclusion == "failure"` or `local_status == "dirty_or_ahead"` before bumping tags.
4. Also report `local_only_repos` (no GitHub remote — never push local-only repos).
```

## 3. Targeted Test & Smoke Matrix

| Domain / Area | Targeted Unit Test | 1-Line Smoke Check |
| :--- | :--- | :--- |
| GitHub domain & release audit | `python -m unittest tests/test_github_domain.py -v` | `python src/github/cli.py --verify --json` |
| Core portal & SQLite export | `python -m unittest tests/test_database_manager.py -v` | `python src/db_export.py --verify` |
| Multi-DB & scrapers | `python -m unittest tests/test_multidb_and_scrapers.py -v` | `python src/scrapers/benchmark_ingest.py --verify` |
| Compatibility & classifiers | `python -m unittest tests/test_compatibility_and_classifiers.py -v` | `python src/compatibility_engine.py --demo` |
| Full suite + repo hygiene | `python -m unittest discover -s tests -v` | `.\doctor.bat --smoke` |

## 4. Common Failures -> Exact Fix

| Symptom | Likely Cause | Exact Fix |
| :--- | :--- | :--- |
| `github_domain` shows stale `last_refreshed_at` | `data/github/live_cache.json` hasn't been refreshed recently | Run `python src/github/cli.py --refresh --verify --json` |
| `gh api` auth error during `--refresh` | GitHub CLI session expired | Run `gh auth status` / `gh auth login` |
| `live_cache.json` accidentally staged | Private repo metadata must never be committed | Keep `data/github/live_cache.json` gitignored; only commit redacted `data/github/repos_public.json` |
| Portal `:8770` returns old routes after edits | Stale `server.py` process still running | Stop and re-run `.\start-server.bat` |
