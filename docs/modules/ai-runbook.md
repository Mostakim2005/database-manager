# AI Domain & `llm` Plugin Runbook (Weak-Model & Operator Guide)

> Step-by-step commands with `--json` outputs for refreshing concrete effort-level benchmarks, adding/updating models, computing blended costs, and rendering the reusable HTML visualization shell.

## 1. Key Paths & Files

| Role | Path |
| :--- | :--- |
| **Tri-source live scraper** | `src/scrapers/multi_site_ai.py` (`OpenRouter` + `Models.dev` + `Artificial Analysis` RSC variants) |
| **Effort comparator & HTML injector** | `src/ai_explorer.py` (`flatten_variants`, `enrich_comparisons`, `render_standalone_html`) |
| **Reusable HTML/Chart.js shell** | `web/ai/viewers/model_explorer_shell.html` (family colors, Auto/Dark/Light theme, hover tooltips, Models & Columns popovers) |
| **Cross-session explorer prefs** | `~/.local/share/llm-explorer-prefs.json` via `GET/POST /api/ai/prefs` (portal) & `/api/prefs` (Antigravity sidecar) |
| **Manual model/effort overrides** | `data/ai/manual_overrides.json` (survives live refreshes) |
| **Master catalog & SQLite** | `data/ai/models_master.json`, `data/ai/ai.sqlite` (`ai_models` + `ai_model_variants`) |
| **Cross-harness `llm` plugin** | `%USERPROFILE%\.agent-framework\plugins\llm\` -> `~/.gemini/config/plugins/llm/` |

## 2. Standard Operations (Copy-Paste Recipes)

### A. Refresh all live models and concrete effort levels
```powershell
python src/scrapers/multi_site_ai.py --live --apply
```
Expected result: updates `data/ai/models_master.{json,csv,md}`, caches raw dumps in `data/ai/live_cache/` (including `aa_variants_live.json`), and recompiles `ai.sqlite` + `database.sqlite`.

### B. Query, filter, sort, and compare against a baseline
```powershell
# Compare selected models against Gemini 4 Hydrogen (Medium), sorted by Value-per-$
python src/ai_explorer.py --models "hydrogen,carbon,neon,sonnet-5.5,deepseek-v4.1,glm-5.3,hy4,qwen4-max,mimo-v2.6-pro" --base "gemini-4-hydrogen:medium" --sort value --json

# Show only Pareto-optimal variants under $2.50/task
python src/ai_explorer.py --pareto --max-cost 2.50 --sort intel --json

# Custom blended $/1M weights (input, output, cache_read, cache_write)
python src/ai_explorer.py --models "hydrogen,sonnet-5.5" --weights "0.60,0.25,0.12,0.03" --sort blended
```

### C. Generate a standalone interactive HTML chart
Reuse the canonical shell (`web/ai/viewers/model_explorer_shell.html`) with any filtered dataset injected into `window.__LLM_SHELL_DATA__`:
```powershell
# --chart options: pareto | bar | effort | delta | ratios | tokens
python src/ai_explorer.py --models "hydrogen,neon,carbon,sonnet-5.5,deepseek-v4.1,glm-5.3,hy4,qwen4-max,mimo-v2.6-pro" --base "gemini-4-hydrogen:medium" --chart pareto --render-html "$env:USERPROFILE\Downloads\llm-explorer.html"
```

### D. Add a new model or override an effort variant safely
Never hand-edit `models_master.json` directly if you want changes to survive the next `--live --apply` sync. Write into `data/ai/manual_overrides.json` via:
```powershell
python src/ai_explorer.py --upsert-id "vendor/new-model" --set-name "New Model" --set-provider "Vendor" --set-effort high --set-intel 55.0 --set-cost-task 1.80 --set-time-task 450 --set-speed 120 --set-in 1.5 --set-out 6.0 --set-cache-read 0.15 --set-cache-write 1.8 --apply-overrides
```

## 3. Verification Checklist

```powershell
python -m unittest discover -s tests -v
python src/db_export.py --verify
python src/db_verify.py --domain ai
python tools/doc_parity_check.py
```
