#!/usr/bin/env python3
"""Database Manager — AI Effort-Variant Explorer, Comparator & HTML Shell Injector.

Zero third-party dependencies (Python 3.10+ Standard Library only).
Reads `data/ai/models_master.json`, flattens concrete per-effort variants,
computes blended token costs, base-model percentage deltas, Pareto frontiers,
custom efficiency ratios, manages `data/ai/manual_overrides.json`, and injects
dynamic payloads into `web/ai/viewers/model_explorer_shell.html`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
AI_DIR = DATA_DIR / "ai"
AI_JSON = AI_DIR / "models_master.json"
OVERRIDES_JSON = AI_DIR / "manual_overrides.json"
SHELL_HTML = ROOT_DIR / "web" / "ai" / "viewers" / "model_explorer_shell.html"
CHART_JS = ROOT_DIR / "web" / "ai" / "vendor" / "chart.umd.min.js"

DEFAULT_BLENDED_WEIGHTS = (0.70, 0.20, 0.08, 0.02)  # input, output, cache_read, cache_write
EFFORT_ALIASES = {
    "xhigh": "xhigh",
    "extra-high": "xhigh",
    "extra_high": "xhigh",
    "ultra": "xhigh",
    "ultra_high": "xhigh",
    "nonreasoning": "non-reasoning",
    "non_reasoning": "non-reasoning",
}


def normalize_effort_name(raw: str | None) -> str:
    """Normalize user/UI effort strings consistently."""
    s = str(raw or "default").strip().lower()
    return EFFORT_ALIASES.get(s, s)


def load_catalog(path: Path = AI_JSON) -> dict[str, Any]:
    """Load `models_master.json` cleanly."""
    return json.loads(path.read_text(encoding="utf-8"))


def compute_blended_price(
    price_in: float,
    price_out: float,
    cache_read: float,
    cache_write: float,
    weights: tuple[float, float, float, float] = DEFAULT_BLENDED_WEIGHTS,
) -> float:
    """Compute weighted blended price per 1M tokens across input/output/cache-read/cache-write."""
    w_in, w_out, w_cr, w_cw = weights
    total_w = w_in + w_out + w_cr + w_cw
    if total_w <= 0:
        return 0.0
    raw = (w_in * price_in + w_out * price_out + w_cr * cache_read + w_cw * cache_write) / total_w
    return round(raw, 4)


def flatten_variants(
    models: list[dict[str, Any]],
    include_synthetic: bool = True,
    weights: tuple[float, float, float, float] = DEFAULT_BLENDED_WEIGHTS,
) -> list[dict[str, Any]]:
    """Flatten every model's concrete effort benchmarks into uniform comparable variant rows."""
    rows: list[dict[str, Any]] = []
    for m in models:
        if not isinstance(m, dict) or not m.get("id"):
            continue
        mid = str(m["id"])
        name = str(m.get("name") or mid)
        provider = str(m.get("provider") or "Unknown")
        scores = m.get("scores") or {}
        pr = m.get("pricing") or {}
        aa = m.get("aa_metrics") or {}

        base_pin = float(pr.get("prompt_per_m") or 0.0)
        base_pout = float(pr.get("completion_per_m") or 0.0)
        base_pcr = float(pr.get("cache_read_per_m") or 0.0)
        base_pcw = float(pr.get("cache_write_per_m") or 0.0)
        base_intel = float(scores.get("intelligence_index") or 0.0)

        eff_bench = m.get("aa_effort_benchmarks") if isinstance(m.get("aa_effort_benchmarks"), dict) else {}
        variants = eff_bench.get("variants") if isinstance(eff_bench.get("variants"), list) else []
        if not variants:
            if not include_synthetic:
                continue
            variants = [{
                "effort": "default",
                "effort_key": "default",
                "is_default": True,
                "is_synthetic": True,
                "aa_index": base_intel,
                "eval_cost_usd": aa.get("cost_per_task_usd"),
                "time_per_task_s": aa.get("time_per_task_s"),
                "speed_tok_s": aa.get("speed_tok_s"),
                "latency_s": aa.get("latency_s"),
                "ttft_s": aa.get("ttft_s"),
                "source": "Catalog Summary",
            }]

        for v in variants:
            if not isinstance(v, dict):
                continue
            is_syn = bool(v.get("is_synthetic"))
            if is_syn and not include_synthetic:
                continue
            eff = normalize_effort_name(v.get("effort"))
            eff_label = "XHigh" if eff == "xhigh" else ("Non-Reasoning" if eff == "non-reasoning" else eff.capitalize())
            pin = float(v["price_in_1m"]) if v.get("price_in_1m") is not None else base_pin
            pout = float(v["price_out_1m"]) if v.get("price_out_1m") is not None else base_pout
            pcr = float(v["cache_read_1m"]) if v.get("cache_read_1m") is not None else base_pcr
            pcw = float(v["cache_write_1m"]) if v.get("cache_write_1m") is not None else base_pcw
            intel = v.get("aa_index")
            intel_f = float(intel) if intel is not None else base_intel
            cost_task = v.get("eval_cost_usd")
            cost_f = float(cost_task) if cost_task is not None else None
            time_task = v.get("time_per_task_s")
            time_f = float(time_task) if time_task is not None else None
            speed = v.get("speed_tok_s")
            speed_f = float(speed) if speed is not None else None
            blended = compute_blended_price(pin, pout, pcr, pcw, weights=weights)

            rows.append({
                "key": f"{mid}:{eff}",
                "model_id": mid,
                "name": name,
                "display_label": f"{name} ({eff_label})" if eff != "default" else name,
                "provider": provider,
                "classification": m.get("classification") or "Frontier",
                "effort": eff,
                "effort_label": eff_label,
                "effort_key": v.get("effort_key") or ("ultra" if eff == "xhigh" else eff),
                "is_default": bool(v.get("is_default")),
                "is_concrete": not is_syn,
                "open_weights": bool(m.get("open_weights")),
                "is_free": bool(pr.get("is_free") or (pin == 0.0 and pout == 0.0)),
                "context_tokens": int(m.get("context_tokens") or 128000),
                "context_window": m.get("context_window") or "128k",
                "aa_index": round(intel_f, 2),
                "cost_per_task_usd": round(cost_f, 4) if cost_f is not None else None,
                "time_per_task_s": round(time_f, 2) if time_f is not None else None,
                "speed_tok_s": round(speed_f, 2) if speed_f is not None else None,
                "latency_s": float(v["latency_s"]) if v.get("latency_s") is not None else None,
                "ttft_s": float(v["ttft_s"]) if v.get("ttft_s") is not None else None,
                "price_in_1m": round(pin, 4),
                "price_out_1m": round(pout, 4),
                "cache_read_1m": round(pcr, 4),
                "cache_write_1m": round(pcw, 4),
                "blended_price_per_m": blended,
                "coding_power": scores.get("coding_power"),
                "code_arena_elo": scores.get("code_arena_elo"),
                "stem_accuracy_pct": scores.get("stem_accuracy_pct"),
                "benchmarks": v.get("benchmarks") or {},
                "source": v.get("source") or "Artificial Analysis Live",
            })
    return rows


def filter_variants(
    variants: list[dict[str, Any]],
    models_query: list[str] | None = None,
    providers: list[str] | None = None,
    efforts: list[str] | None = None,
    min_intel: float | None = None,
    max_cost: float | None = None,
    free_only: bool = False,
    open_weights_only: bool = False,
    concrete_only: bool = False,
) -> list[dict[str, Any]]:
    """Filter flattened variants by model names/IDs, providers, effort, and thresholds."""
    mq = [q.strip().lower() for q in (models_query or []) if q.strip()]
    pq = [p.strip().lower() for p in (providers or []) if p.strip()]
    eq = [normalize_effort_name(e) for e in (efforts or []) if e.strip()]

    out: list[dict[str, Any]] = []
    for v in variants:
        if mq:
            hay = f"{v['key']} {v['model_id']} {v['name']} {v['display_label']}".lower()
            if not any(q in hay for q in mq):
                continue
        if pq and not any(p in v["provider"].lower() for p in pq):
            continue
        if eq and v["effort"] not in eq:
            continue
        if min_intel is not None and v["aa_index"] < min_intel:
            continue
        if max_cost is not None:
            if v["cost_per_task_usd"] is None or v["cost_per_task_usd"] > max_cost:
                continue
        if free_only and not v["is_free"]:
            continue
        if open_weights_only and not v["open_weights"]:
            continue
        if concrete_only and not v["is_concrete"]:
            continue
        out.append(v)
    return out


def resolve_base_variant(variants: list[dict[str, Any]], base_spec: str | None) -> dict[str, Any] | None:
    """Find the matching base variant from a flexible key/name/effort selector."""
    if not variants:
        return None
    if not base_spec:
        for pref in ("google/gemini-4-hydrogen:medium", "gemini-4-hydrogen:medium"):
            for v in variants:
                if pref in v["key"].lower():
                    return v
        return variants[0]

    spec = base_spec.strip().lower()
    if ":" in spec:
        m_part, e_part = spec.rsplit(":", 1)
        e_norm = normalize_effort_name(e_part)
        for v in variants:
            if v["key"].lower() == f"{m_part}:{e_norm}":
                return v
        for v in variants:
            if (m_part in v["model_id"].lower() or m_part in v["name"].lower()) and v["effort"] == e_norm:
                return v
    for v in variants:
        if spec == v["key"].lower() or spec == v["model_id"].lower():
            return v
    for v in variants:
        if spec in v["key"].lower() or spec in v["display_label"].lower():
            return v
    return variants[0]


def enrich_comparisons(
    variants: list[dict[str, Any]],
    base_variant: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Compute Pareto optimality, % deltas vs base, and efficiency ratios across variants."""
    # Dynamic Pareto frontier over (cost_per_task_usd, aa_index)
    costed = [v for v in variants if v.get("cost_per_task_usd") is not None and v["cost_per_task_usd"] > 0]
    pareto_keys: set[str] = set()
    for v in costed:
        dominated = any(
            o["key"] != v["key"]
            and o["aa_index"] >= v["aa_index"]
            and o["cost_per_task_usd"] <= v["cost_per_task_usd"]
            and (o["aa_index"] > v["aa_index"] or o["cost_per_task_usd"] < v["cost_per_task_usd"])
            for o in costed
        )
        if not dominated:
            pareto_keys.add(v["key"])

    b_intel = (base_variant or {}).get("aa_index") or 40.0
    b_cost = (base_variant or {}).get("cost_per_task_usd") or 1.0
    b_blend = (base_variant or {}).get("blended_price_per_m") or 1.0
    b_time = (base_variant or {}).get("time_per_task_s") or 1.0
    b_speed = (base_variant or {}).get("speed_tok_s") or 1.0

    enriched: list[dict[str, Any]] = []
    for v in variants:
        row = dict(v)
        intel = row["aa_index"]
        cost = row.get("cost_per_task_usd")
        blend = row.get("blended_price_per_m") or 0.0
        t_task = row.get("time_per_task_s")
        speed = row.get("speed_tok_s")

        intel_pct = ((intel / b_intel) - 1.0) * 100.0 if b_intel > 0 else None
        cost_mult = (cost / b_cost) if (cost is not None and b_cost > 0) else None
        cost_pct = ((cost_mult - 1.0) * 100.0) if cost_mult is not None else None
        blend_mult = (blend / b_blend) if b_blend > 0 else None
        blend_pct = ((blend_mult - 1.0) * 100.0) if blend_mult is not None else None
        time_pct = (((t_task / b_time) - 1.0) * 100.0) if (t_task is not None and b_time > 0) else None
        speed_pct = (((speed / b_speed) - 1.0) * 100.0) if (speed is not None and b_speed > 0) else None
        tok_vol_vs_base = (cost_mult / blend_mult) if (cost_mult is not None and blend_mult and blend_mult > 0) else None
        value_per_dollar = ((intel / b_intel) / cost_mult) if (b_intel > 0 and cost_mult and cost_mult > 0) else None
        price_to_intel = (cost / intel) if (cost is not None and intel > 0) else None
        intel_per_dollar = (intel / cost) if (cost is not None and cost > 0) else None
        marginal_ratio = (intel_pct / cost_pct) if (intel_pct is not None and cost_pct is not None and abs(cost_pct) > 1e-6) else None

        row.update({
            "pareto_optimal": row["key"] in pareto_keys,
            "base_key": (base_variant or {}).get("key"),
            "intel_delta": round(intel - b_intel, 2),
            "intel_pct": round(intel_pct, 2) if intel_pct is not None else None,
            "cost_mult": round(cost_mult, 3) if cost_mult is not None else None,
            "cost_pct": round(cost_pct, 2) if cost_pct is not None else None,
            "blended_pct": round(blend_pct, 2) if blend_pct is not None else None,
            "time_pct": round(time_pct, 2) if time_pct is not None else None,
            "speed_pct": round(speed_pct, 2) if speed_pct is not None else None,
            "est_token_vol_vs_base": round(tok_vol_vs_base, 3) if tok_vol_vs_base is not None else None,
            "value_per_dollar": round(value_per_dollar, 3) if value_per_dollar is not None else None,
            "price_to_intel": round(price_to_intel, 5) if price_to_intel is not None else None,
            "intel_per_dollar": round(intel_per_dollar, 2) if intel_per_dollar is not None else None,
            "marginal_gain_per_cost_pct": round(marginal_ratio, 3) if marginal_ratio is not None else None,
        })
        enriched.append(row)
    return enriched


def sort_variants(variants: list[dict[str, Any]], sort_by: str = "intel", ascending: bool = False) -> list[dict[str, Any]]:
    """Sort enriched variant rows deterministically, keeping None values at the end."""
    field_map = {
        "intel": "aa_index",
        "cost": "cost_per_task_usd",
        "time": "time_per_task_s",
        "speed": "speed_tok_s",
        "blended": "blended_price_per_m",
        "value": "value_per_dollar",
        "ratio": "intel_per_dollar",
        "price_to_intel": "price_to_intel",
        "intel_pct": "intel_pct",
        "cost_pct": "cost_pct",
    }
    key_name = field_map.get(sort_by, "aa_index")
    default_asc = sort_by in ("cost", "time", "blended", "price_to_intel", "cost_pct")
    asc = ascending if ascending else default_asc if sort_by in ("cost", "time", "blended", "price_to_intel") else False

    present = [v for v in variants if v.get(key_name) is not None]
    missing = [v for v in variants if v.get(key_name) is None]
    present.sort(key=lambda v: float(v[key_name]), reverse=not asc)
    return present + missing


def render_standalone_html(
    payload: dict[str, Any],
    output_path: Path,
    shell_path: Path = SHELL_HTML,
    chart_js_path: Path = CHART_JS,
) -> Path:
    """Inject JSON payload + inline Chart.js into reusable shell HTML for standalone offline use."""
    html = shell_path.read_text(encoding="utf-8")
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    inject_block = f"<script>window.__LLM_SHELL_DATA__ = {data_json};</script>"

    if "<!-- __LLM_INJECT_DATA__ -->" in html:
        html = html.replace("<!-- __LLM_INJECT_DATA__ -->", inject_block, 1)
    else:
        html = html.replace("</head>", f"  {inject_block}\n</head>", 1)

    if chart_js_path.exists():
        chart_src = chart_js_path.read_text(encoding="utf-8").replace("</script>", "<\\/script>")
        html = html.replace(
            '<script src="../vendor/chart.umd.min.js"></script>',
            f"<script>{chart_src}</script>",
            1,
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8", newline="\n")
    return output_path


def upsert_override_entry(
    model_id: str,
    name: str | None = None,
    provider: str | None = None,
    effort: str | None = None,
    aa_index: float | None = None,
    cost_per_task: float | None = None,
    time_per_task: float | None = None,
    speed_tok_s: float | None = None,
    price_in: float | None = None,
    price_out: float | None = None,
    cache_read: float | None = None,
    cache_write: float | None = None,
    overrides_path: Path = OVERRIDES_JSON,
) -> dict[str, Any]:
    """Add or update a custom model or effort-variant override in `manual_overrides.json`."""
    if overrides_path.exists():
        doc = json.loads(overrides_path.read_text(encoding="utf-8"))
    else:
        doc = {"description": "Manual model additions and per-effort overrides.", "overrides": {}, "models": []}

    catalog = load_catalog()
    existing_ids = {m["id"] for m in catalog.get("models", [])}

    pricing_patch = {
        k: v for k, v in (
            ("prompt_per_m", price_in),
            ("completion_per_m", price_out),
            ("cache_read_per_m", cache_read),
            ("cache_write_per_m", cache_write),
        ) if v is not None
    }
    variant_patch = None
    if effort:
        eff = normalize_effort_name(effort)
        variant_patch = {
            k: v for k, v in (
                ("effort", eff),
                ("aa_index", aa_index),
                ("eval_cost_usd", cost_per_task),
                ("time_per_task_s", time_per_task),
                ("speed_tok_s", speed_tok_s),
                ("price_in_1m", price_in),
                ("price_out_1m", price_out),
                ("cache_read_1m", cache_read),
                ("cache_write_1m", cache_write),
                ("source", "Manual Override"),
            ) if v is not None
        }

    if model_id in existing_ids:
        ov = doc.setdefault("overrides", {}).setdefault(model_id, {})
        if name:
            ov["name"] = name
        if provider:
            ov["provider"] = provider
        if pricing_patch:
            ov.setdefault("pricing", {}).update(pricing_patch)
        if aa_index is not None and not effort:
            ov.setdefault("scores", {})["intelligence_index"] = aa_index
        if variant_patch:
            cur = [v for v in ov.get("variants", []) if normalize_effort_name(v.get("effort")) != variant_patch["effort"]]
            cur.append(variant_patch)
            ov["variants"] = cur
        action = "updated_override"
    else:
        models_list = doc.setdefault("models", [])
        target = next((m for m in models_list if m.get("id") == model_id), None)
        if target is None:
            target = {"id": model_id, "name": name or model_id, "provider": provider or "Custom", "pricing": {}, "scores": {}, "aa_metrics": {}, "variants": []}
            models_list.append(target)
        if name:
            target["name"] = name
        if provider:
            target["provider"] = provider
        if pricing_patch:
            target.setdefault("pricing", {}).update(pricing_patch)
        if aa_index is not None:
            target.setdefault("scores", {})["intelligence_index"] = aa_index
        if cost_per_task is not None:
            target.setdefault("aa_metrics", {})["cost_per_task_usd"] = cost_per_task
        if time_per_task is not None:
            target.setdefault("aa_metrics", {})["time_per_task_s"] = time_per_task
        if speed_tok_s is not None:
            target.setdefault("aa_metrics", {})["speed_tok_s"] = speed_tok_s
        if variant_patch:
            cur = [v for v in target.get("variants", []) if normalize_effort_name(v.get("effort")) != variant_patch["effort"]]
            cur.append(variant_patch)
            target["variants"] = cur
        action = "upserted_custom_model"

    overrides_path.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return {"action": action, "model_id": model_id, "overrides_file": str(overrides_path)}


def _parse_weights(raw: str | None) -> tuple[float, float, float, float]:
    if not raw:
        return DEFAULT_BLENDED_WEIGHTS
    parts = [float(x.strip()) for x in raw.split(",") if x.strip()]
    while len(parts) < 4:
        parts.append(0.0)
    return (parts[0], parts[1], parts[2], parts[3])


def main() -> None:
    parser = argparse.ArgumentParser(description="AI Effort-Variant Comparator & Explorer Shell Injector")
    parser.add_argument("--models", help="Comma-separated model ID/name filters (e.g. hydrogen,neon,sonnet-5.5)")
    parser.add_argument("--provider", help="Comma-separated provider filters")
    parser.add_argument("--effort", help="Comma-separated effort filters (low,medium,high,xhigh,max,default)")
    parser.add_argument("--base", help="Baseline model[:effort] (e.g. gemini-4-hydrogen:medium)")
    parser.add_argument("--sort", default="intel", choices=["intel", "cost", "time", "speed", "blended", "value", "ratio", "price_to_intel", "intel_pct", "cost_pct"])
    parser.add_argument("--asc", action="store_true", help="Sort ascending")
    parser.add_argument("--min-intel", type=float)
    parser.add_argument("--max-cost", type=float)
    parser.add_argument("--pareto", action="store_true", help="Show Pareto-optimal variants only")
    parser.add_argument("--concrete-only", action="store_true", help="Exclude summary fallback rows")
    parser.add_argument("--free", action="store_true", help="Free models only")
    parser.add_argument("--open-weights", action="store_true", help="Open-weights models only")
    parser.add_argument("--weights", help="Blended token mix weights in,out,cache_read,cache_write (default 0.70,0.20,0.08,0.02)")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--json", action="store_true", help="Output structured JSON")
    parser.add_argument("--chart", choices=["pareto", "bar", "effort", "delta", "ratios", "tokens"], help="Initial chart tab when rendering HTML")
    parser.add_argument("--render-html", help="Write standalone pre-populated HTML shell (default: ~/Downloads/llm-explorer.html when --chart is passed)")
    # Override / Add flags
    parser.add_argument("--upsert-id", help="Model ID to add or patch in manual_overrides.json")
    parser.add_argument("--set-name", help="Display name for --upsert-id")
    parser.add_argument("--set-provider", help="Provider for --upsert-id")
    parser.add_argument("--set-effort", help="Effort tier for --upsert-id")
    parser.add_argument("--set-intel", type=float)
    parser.add_argument("--set-cost-task", type=float)
    parser.add_argument("--set-time-task", type=float)
    parser.add_argument("--set-speed", type=float)
    parser.add_argument("--set-in", type=float)
    parser.add_argument("--set-out", type=float)
    parser.add_argument("--set-cache-read", type=float)
    parser.add_argument("--set-cache-write", type=float)
    parser.add_argument("--apply-overrides", action="store_true", help="Re-apply overrides into models_master.json and SQLite")
    args = parser.parse_args()

    if args.upsert_id:
        res = upsert_override_entry(
            model_id=args.upsert_id,
            name=args.set_name,
            provider=args.set_provider,
            effort=args.set_effort,
            aa_index=args.set_intel,
            cost_per_task=args.set_cost_task,
            time_per_task=args.set_time_task,
            speed_tok_s=args.set_speed,
            price_in=args.set_in,
            price_out=args.set_out,
            cache_read=args.set_cache_read,
            cache_write=args.set_cache_write,
        )
        if args.apply_overrides:
            sys.path.insert(0, str(ROOT_DIR / "src"))
            from scrapers.multi_site_ai import apply_ai_update, apply_manual_overrides
            cat = load_catalog()
            cat["models"] = apply_manual_overrides(cat.get("models", []))
            cat["metadata"]["total_models"] = len(cat["models"])
            apply_ai_update(cat)
            res["recompiled"] = True
        print(json.dumps(res, indent=2))
        return

    weights = _parse_weights(args.weights)
    cat = load_catalog()
    all_variants = flatten_variants(cat.get("models", []), include_synthetic=not args.concrete_only, weights=weights)
    filtered = filter_variants(
        all_variants,
        models_query=args.models.split(",") if args.models else None,
        providers=args.provider.split(",") if args.provider else None,
        efforts=args.effort.split(",") if args.effort else None,
        min_intel=args.min_intel,
        max_cost=args.max_cost,
        free_only=args.free,
        open_weights_only=args.open_weights,
        concrete_only=args.concrete_only,
    )
    base_var = resolve_base_variant(all_variants if args.base else filtered or all_variants, args.base)
    enriched = enrich_comparisons(filtered, base_var)
    if args.pareto:
        enriched = [v for v in enriched if v["pareto_optimal"]]
    sorted_rows = sort_variants(enriched, sort_by=args.sort, ascending=args.asc)
    if args.limit and args.limit > 0:
        sorted_rows = sorted_rows[: args.limit]

    out_html_path: str | None = None
    if args.render_html or args.chart:
        target = Path(args.render_html) if args.render_html else (Path.home() / "Downloads" / "llm-explorer.html")
        payload = {
            "generated_from": "Database Manager :: ai_explorer.py",
            "initial_chart": args.chart or "pareto",
            "base_key": (base_var or {}).get("key"),
            "weights": list(weights),
            "filters": {"models": args.models, "provider": args.provider, "effort": args.effort},
            "variants": sorted_rows,
        }
        rendered = render_standalone_html(payload, target)
        out_html_path = str(rendered)

    if args.json:
        print(json.dumps({
            "count": len(sorted_rows),
            "base": (base_var or {}).get("key"),
            "weights": list(weights),
            "html_chart": out_html_path,
            "variants": sorted_rows,
        }, indent=2))
        return

    if out_html_path:
        print(f"Rendered interactive shell -> {out_html_path}")
    print(f"Variants: {len(sorted_rows)} | Base: {(base_var or {}).get('display_label', 'N/A')} | Weights(in,out,cr,cw)={weights}")
    print(f"{'Model (Effort)':34s} | {'AA':>5s} | {'$/Task':>7s} | {'Time(s)':>7s} | {'In/Out/CR/CW':>21s} | {'Blend':>6s} | {'Intel%':>7s} | {'Cost%':>7s} | {'Val':>5s} | P")
    print("-" * 124)
    for r in sorted_rows:
        cost_s = f"${r['cost_per_task_usd']:.2f}" if r["cost_per_task_usd"] is not None else "  --"
        time_s = f"{r['time_per_task_s']:.0f}s" if r["time_per_task_s"] is not None else "  --"
        pr_s = f"{r['price_in_1m']:g}/{r['price_out_1m']:g}/{r['cache_read_1m']:g}/{r['cache_write_1m']:g}"
        ip_s = f"{r['intel_pct']:+.1f}%" if r["intel_pct"] is not None else "  --"
        cp_s = f"{r['cost_pct']:+.1f}%" if r["cost_pct"] is not None else "  --"
        val_s = f"{r['value_per_dollar']:.2f}x" if r["value_per_dollar"] is not None else " --"
        p_s = "*" if r["pareto_optimal"] else " "
        print(f"{r['display_label'][:34]:34s} | {r['aa_index']:5.1f} | {cost_s:>7s} | {time_s:>7s} | {pr_s:>21s} | ${r['blended_price_per_m']:5.2f} | {ip_s:>7s} | {cp_s:>7s} | {val_s:>5s} | {p_s}")


if __name__ == "__main__":
    main()
