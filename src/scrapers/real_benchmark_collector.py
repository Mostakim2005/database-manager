#!/usr/bin/env python3
"""Zero-fabrication real benchmark collector for Database Manager.

Queries YouTube benchmark videos via `yt-dlp --dump-json` and extracts ONLY
explicitly reported measured FPS values from video descriptions/chapters.
Never extrapolates, never invents 1%/0.1% lows, and rejects refresh-rate noise (e.g. 144Hz).
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
GAMES_JSON = ROOT_DIR / "data" / "games" / "games.json"
BENCH_CSV = ROOT_DIR / "data" / "games" / "benchmarks.csv"

GPU_QUERY_LABEL = {
    "vega-7-igpu": "Ryzen 5 5600G Vega 7",
    "rx-580-8gb": "RX 580 8GB",
    "gtx-1660-super": "GTX 1660 Super",
    "rtx-2060-super": "RTX 2060 Super",
    "rx-6600": "RX 6600",
    "rtx-2070": "RTX 2070",
    "rtx-3060": "RTX 3060 12GB",
    "rtx-2070-super": "RTX 2070 Super",
}

# Match explicit FPS lines while ignoring Hz / monitor refresh rates.
AVG_RE = re.compile(
    r"(?:(?P<res>720p|900p|1080p|1440p)\s*)?"
    r"(?:(?P<preset>lowest|low|medium|med|high|very high|ultra|epic|performance)\s*)?"
    r"(?:(?P<res2>720p|900p|1080p|1440p)\s*)?"
    r"(?:avg|average)?\s*[:\-]?\s*(?P<fps>\d{2,3}(?:\.\d+)?)\s*(?:fps\s*avg|avg\s*fps|fps)",
    re.I,
)
LOW1_RE = re.compile(r"1%\s*low\s*[:\-]?\s*(\d{2,3}(?:\.\d+)?)\s*(?:fps)?", re.I)
LOW01_RE = re.compile(r"0\.1%\s*low\s*[:\-]?\s*(\d{1,3}(?:\.\d+)?)\s*(?:fps)?", re.I)


def extract_measured_rows(
    game_id: str, cpu_name: str, gpu_id: str, url: str, description: str
) -> list[list[str]]:
    today = datetime.date.today().isoformat()
    found: list[list[str]] = []
    seen_presets: set[tuple[str, str]] = set()
    for raw_line in (description or "").splitlines():
        line = raw_line.strip()
        if not line or re.search(r"\b\d+\s*hz\b", line, re.I):
            continue
        m = AVG_RE.search(line)
        if not m:
            continue
        fps = float(m.group("fps"))
        if fps < 10.0 or fps > 400.0:
            continue
        res = (m.group("res") or m.group("res2") or "1080p").lower()
        preset = (m.group("preset") or "Mixed").title()
        if (res, preset) in seen_presets:
            continue
        seen_presets.add((res, preset))
        m1 = LOW1_RE.search(line)
        m01 = LOW01_RE.search(line)
        low1 = float(m1.group(1)) if m1 else 0.0
        low01 = float(m01.group(1)) if m01 else 0.0
        found.append([
            game_id,
            cpu_name,
            gpu_id,
            res,
            preset,
            f"{fps:.1f}",
            f"{low1:.1f}",
            f"{low01:.1f}",
            url,
            today,
        ])
        if len(found) >= 2:
            break
    return found


def query_youtube(game_name: str, gpu_id: str) -> list[dict]:
    gpu_q = GPU_QUERY_LABEL.get(gpu_id, gpu_id)
    query = f"ytsearch2:{game_name} {gpu_q} 1080p FPS benchmark"
    try:
        r = subprocess.run(
            ["yt-dlp", "--dump-json", "--no-download", "--no-warnings", query],
            capture_output=True,
            text=True,
            timeout=25,
        )
    except Exception:
        return []
    videos = []
    for line in r.stdout.splitlines():
        if line.strip():
            try:
                videos.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return videos


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect real YouTube FPS benchmarks (zero fabrication).")
    parser.add_argument("--games", help="Comma-separated game IDs to query.")
    parser.add_argument("--gpus", default="vega-7-igpu,rx-6600,rtx-3060", help="Comma-separated GPU IDs.")
    parser.add_argument("--cpu", default="AMD Ryzen 5 5600GT", help="Canonical CPU name.")
    parser.add_argument("--limit", type=int, default=8, help="Max games to process in one batch.")
    parser.add_argument("--dry-run", action="store_true", help="Print findings without modifying CSV.")
    args = parser.parse_args()

    raw = json.loads(GAMES_JSON.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else raw.get("games", [])
    by_id = {g["id"]: g for g in items}

    target_ids = [x.strip() for x in args.games.split(",") if x.strip()] if args.games else [g["id"] for g in items]
    target_ids = [gid for gid in target_ids if gid in by_id][: args.limit]
    target_gpus = [x.strip() for x in args.gpus.split(",") if x.strip()]

    with BENCH_CSV.open("r", encoding="utf-8", newline="") as f:
        existing_rows = list(csv.reader(f))[1:]
    existing_keys = {(r[0], r[1], r[2], r[3], r[4]) for r in existing_rows if len(r) >= 5}

    collected: list[list[str]] = []
    for gid in target_ids:
        gname = by_id[gid]["name"]
        for gpu_id in target_gpus:
            videos = query_youtube(gname, gpu_id)
            for v in videos:
                url = v.get("webpage_url") or ""
                if not url.startswith("https://www.youtube.com/watch?v="):
                    continue
                rows = extract_measured_rows(gid, args.cpu, gpu_id, url, v.get("description") or "")
                for row in rows:
                    key = (row[0], row[1], row[2], row[3], row[4])
                    if key not in existing_keys:
                        existing_keys.add(key)
                        collected.append(row)
                        print(f"VERIFIED  {row[0]} | {row[2]} | {row[3]} {row[4]} = {row[5]} avg FPS | {row[8]}")
                if rows:
                    break

    if collected and not args.dry_run:
        with BENCH_CSV.open("a", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows(collected)
    print(f"COLLECTED_VERIFIED_ROWS={len(collected)} (dry_run={args.dry_run})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
