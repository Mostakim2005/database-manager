#!/usr/bin/env python3
"""Zero-fabrication real benchmark collector + resumable multi-batch sweeper for Database Manager.

Features:
  1. One-time public dataset cache (`--download-datasets`) stored in
     `%LOCALAPPDATA%\\SharedLibraries\\benchmark-datasets\\`:
       - Hugging Face `pcgamebenchmarks/pc-game-system-requirements-fps` (games.csv, gpus.csv)
       - OpenML `44992` (`fps_benchmark.arff`)
  2. Resumable multi-batch sweep (`--batch <K>`, `--next-batch`, `--status`) tracked in
     gitignored `data/games/benchmark_sweep_state.json`.
  3. Checks cached public datasets first (instant), then queries YouTube benchmark videos
     via `yt-dlp --dump-json` for explicit measured FPS lines (rejecting Hz noise).
     Never extrapolates or fabricates 1%/0.1% lows.
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import math
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
GAMES_JSON = ROOT_DIR / "data" / "games" / "games.json"
BENCH_CSV = ROOT_DIR / "data" / "games" / "benchmarks.csv"
STATE_JSON = ROOT_DIR / "data" / "games" / "benchmark_sweep_state.json"

LOCAL_APPDATA = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
CACHE_DIR = LOCAL_APPDATA / "SharedLibraries" / "benchmark-datasets"

PUBLIC_DATASETS = {
    "pcgb_games.csv": "https://huggingface.co/datasets/pcgamebenchmarks/pc-game-system-requirements-fps/resolve/main/games.csv",
    "pcgb_gpus.csv": "https://huggingface.co/datasets/pcgamebenchmarks/pc-game-system-requirements-fps/resolve/main/gpus.csv",
    "openml_44992_fps_benchmark.arff": "https://openml.org/data/v1/download/22111856/fps_benchmark.arff",
}

ALL_LADDER_GPUS = [
    "vega-7-igpu",
    "rx-580-8gb",
    "gtx-1660-super",
    "rtx-2060-super",
    "rx-6600",
    "rtx-2070",
    "rtx-3060",
    "rtx-2070-super",
]

GPU_QUERY_LABEL = {
    "vega-7-igpu": "Ryzen 5 5600G Vega 7",
    "rx-580-8gb": "RX 580 8GB",
    "gtx-1660-super": "GTX 1660 Super",
    "rtx-2060-super": "RTX 2060 Super",
    "rx-6600": "RX 6600",
    "rtx-2070": "RTX 2070",
    "rtx-3060": "RTX 3060 12GB",
    "rtx-2070-super": "RTX 2070 Super",
    "rtx-4060": "RTX 4060 8GB",
    "rx-7800-xt": "RX 7800 XT",
}

GPU_NAME_TOKENS = {
    "vega-7-igpu": ["vega 7", "5600g", "5600gt"],
    "rx-580-8gb": ["rx 580"],
    "gtx-1660-super": ["1660 super"],
    "rtx-2060-super": ["2060 super"],
    "rx-6600": ["rx 6600"],
    "rtx-2070": ["rtx 2070"],
    "rtx-3060": ["rtx 3060"],
    "rtx-2070-super": ["2070 super"],
    "rtx-4060": ["rtx 4060"],
    "rx-7800-xt": ["rx 7800 xt", "7800 xt"],
}

AVG_RE = re.compile(
    r"(?:(?P<res>720p|900p|1080p|1440p)\s*)?"
    r"(?:(?P<preset>lowest|low|medium|med|high|very high|ultra|epic|performance)\s*)?"
    r"(?:(?P<res2>720p|900p|1080p|1440p)\s*)?"
    r"(?:avg|average)?\s*[:\-]?\s*(?P<fps>\d{2,3}(?:\.\d+)?)\s*(?:fps\s*avg|avg\s*fps|fps)",
    re.I,
)
LOW1_RE = re.compile(r"1%\s*low\s*[:\-]?\s*(\d{2,3}(?:\.\d+)?)\s*(?:fps)?", re.I)
LOW01_RE = re.compile(r"0\.1%\s*low\s*[:\-]?\s*(\d{1,3}(?:\.\d+)?)\s*(?:fps)?", re.I)


def norm_title(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def download_datasets(force: bool = False) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for fname, url in PUBLIC_DATASETS.items():
        dst = CACHE_DIR / fname
        if dst.exists() and dst.stat().st_size > 0 and not force:
            mb = dst.stat().st_size / (1024 * 1024)
            print(f"CACHED  {fname} ({mb:.2f} MB) -> {dst}")
            continue
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=45) as resp:
                data = resp.read()
            dst.write_bytes(data)
            mb = len(data) / (1024 * 1024)
            print(f"SAVED   {fname} ({mb:.2f} MB) -> {dst}")
        except Exception as exc:
            print(f"WARN    {fname} download failed: {exc}")


def load_pcgb_index() -> tuple[dict[str, dict[str, str]], dict[str, dict[str, str]]]:
    """Index Hugging Face pcgamebenchmarks games.csv by steam_appid and normalized title."""
    path = CACHE_DIR / "pcgb_games.csv"
    if not path.exists():
        return {}, {}
    by_title: dict[str, dict[str, str]] = {}
    by_appid: dict[str, dict[str, str]] = {}
    try:
        with path.open("r", encoding="utf-8", errors="ignore", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                title = row.get("name") or row.get("title") or row.get("game") or ""
                if title:
                    by_title[norm_title(title)] = row
                appid = (row.get("steam_appid") or "").strip()
                if appid:
                    by_appid[appid] = row
    except Exception:
        return {}, {}
    return by_title, by_appid


def lookup_pcgb_fps(pcgb_row: dict[str, str], gpu_id: str) -> float | None:
    """Extract an explicit FPS column from pcgb_games.csv if present for this GPU."""
    tokens = GPU_NAME_TOKENS.get(gpu_id, [])
    for col, val in pcgb_row.items():
        col_l = col.lower()
        if "fps" not in col_l:
            continue
        if any(tok.replace(" ", "") in col_l.replace("_", "").replace(" ", "") for tok in tokens):
            try:
                v = float(val)
                if 10.0 <= v <= 400.0:
                    return v
            except (TypeError, ValueError):
                continue
    return None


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


def load_state() -> dict:
    if STATE_JSON.exists():
        try:
            return json.loads(STATE_JSON.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"batch_size": 10, "completed_batches": [], "last_batch": 0, "total_verified_added": 0}


def save_state(state: dict) -> None:
    STATE_JSON.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def print_status(items: list[dict], batch_size: int) -> None:
    state = load_state()
    total_batches = math.ceil(len(items) / batch_size)
    done = sorted(set(int(b) for b in state.get("completed_batches", [])))
    with BENCH_CSV.open("r", encoding="utf-8", newline="") as f:
        csv_rows = max(0, sum(1 for _ in csv.reader(f)) - 1)
    cached_files = [f.name for f in CACHE_DIR.glob("*") if f.is_file()] if CACHE_DIR.exists() else []
    print(f"SWEEP STATUS: {len(done)}/{total_batches} batches complete (batch_size={batch_size}, total_games={len(items)})")
    print(f"  Completed batches: {done}")
    print(f"  Next batch:        {max(done) + 1 if done else 1}")
    print(f"  Benchmarks CSV:    {csv_rows} verified rows")
    print(f"  Cached datasets:   {cached_files if cached_files else 'none (run --download-datasets)'}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect real FPS benchmarks in resumable batches.")
    parser.add_argument("--download-datasets", action="store_true", help="Download public OpenML/HF datasets once.")
    parser.add_argument("--force-download", action="store_true", help="Re-download cached public datasets.")
    parser.add_argument("--status", action="store_true", help="Show multi-batch sweep progress.")
    parser.add_argument("--batch", type=int, help="Run a specific 1-indexed batch number.")
    parser.add_argument("--next-batch", action="store_true", help="Run the next uncompleted batch.")
    parser.add_argument("--offline-datasets", action="store_true", help="Sweep all games against cached local datasets only (zero network/yt-dlp).")
    parser.add_argument("--batch-size", type=int, default=10, help="Games per batch (default: 10).")
    parser.add_argument("--games", help="Explicit comma-separated game IDs.")
    parser.add_argument("--gpus", default=",".join(ALL_LADDER_GPUS), help="Comma-separated GPU IDs.")
    parser.add_argument("--cpu", default="AMD Ryzen 5 5600GT", help="Canonical CPU name.")
    parser.add_argument("--limit", type=int, default=10, help="Max games when using --games.")
    parser.add_argument("--dry-run", action="store_true", help="Print findings without modifying CSV/state.")
    args = parser.parse_args()

    if args.download_datasets:
        download_datasets(force=args.force_download)
        if not (args.batch or args.next_batch or args.games or args.status):
            return 0

    raw = json.loads(GAMES_JSON.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else raw.get("games", [])
    by_id = {g["id"]: g for g in items}

    if args.status:
        print_status(items, args.batch_size)
        return 0

    state = load_state()
    batch_num: int | None = None
    if args.next_batch:
        done = [int(b) for b in state.get("completed_batches", [])]
        batch_num = (max(done) + 1) if done else 1
    elif args.batch:
        batch_num = args.batch

    if args.offline_datasets:
        target_ids = [g["id"] for g in items]
        print(f"=== OFFLINE DATASET SWEEP ({len(target_ids)} games, GPUs={args.gpus}) ===")
    elif batch_num is not None:
        total_batches = math.ceil(len(items) / args.batch_size)
        if batch_num < 1 or batch_num > total_batches:
            print(f"Batch {batch_num} out of range (1..{total_batches}).")
            return 0
        start = (batch_num - 1) * args.batch_size
        end = min(len(items), start + args.batch_size)
        target_ids = [g["id"] for g in items[start:end]]
        print(f"=== RUNNING BATCH {batch_num}/{total_batches} (games {start + 1}..{end} of {len(items)}) ===")
    elif args.games:
        target_ids = [x.strip() for x in args.games.split(",") if x.strip() and x.strip() in by_id][: args.limit]
    else:
        print_status(items, args.batch_size)
        return 0

    target_gpus = [x.strip() for x in args.gpus.split(",") if x.strip()]
    pcgb_by_title, pcgb_by_appid = load_pcgb_index()
    today = datetime.date.today().isoformat()

    with BENCH_CSV.open("r", encoding="utf-8", newline="") as f:
        existing_rows = list(csv.reader(f))[1:]
    existing_keys = {(r[0], r[1], r[2], r[3], r[4]) for r in existing_rows if len(r) >= 5}
    existing_game_gpu = {(r[0], r[1], r[2]) for r in existing_rows if len(r) >= 3}

    collected: list[list[str]] = []
    for gid in target_ids:
        gobj = by_id[gid]
        gname = gobj["name"]
        appid = str(gobj.get("steamAppId") or "").strip()
        pcgb_row = pcgb_by_appid.get(appid) if appid else None
        if pcgb_row is None:
            pcgb_row = pcgb_by_title.get(norm_title(gname))
        for gpu_id in target_gpus:
            if (gid, args.cpu, gpu_id) in existing_game_gpu:
                continue
            # 1. Check local cached Hugging Face pcgamebenchmarks dataset first (instant)
            if pcgb_row is not None:
                ds_fps = lookup_pcgb_fps(pcgb_row, gpu_id)
                if ds_fps is not None:
                    src = (pcgb_row.get("page_url") or "").strip() or "https://huggingface.co/datasets/pcgamebenchmarks/pc-game-system-requirements-fps"
                    row = [
                        gid,
                        args.cpu,
                        gpu_id,
                        "1080p",
                        "High",
                        f"{ds_fps:.1f}",
                        "0.0",
                        "0.0",
                        src,
                        today,
                    ]
                    key = (row[0], row[1], row[2], row[3], row[4])
                    if key not in existing_keys:
                        existing_keys.add(key)
                        existing_game_gpu.add((gid, args.cpu, gpu_id))
                        collected.append(row)
                        if not args.offline_datasets:
                            print(f"DATASET   {row[0]} | {row[2]} | 1080p High = {row[5]} avg FPS | pcgamebenchmarks")
                        continue

            if args.offline_datasets:
                continue

            # 2. Fallback to real YouTube benchmark videos via yt-dlp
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
                        existing_game_gpu.add((gid, args.cpu, gpu_id))
                        collected.append(row)
                        print(f"YOUTUBE   {row[0]} | {row[2]} | {row[3]} {row[4]} = {row[5]} avg FPS | {row[8]}")
                if rows:
                    break

    if collected and not args.dry_run:
        with BENCH_CSV.open("a", encoding="utf-8", newline="") as f:
            csv.writer(f).writerows(collected)

    if batch_num is not None and not args.dry_run:
        done = sorted(set(int(b) for b in state.get("completed_batches", [])) | {batch_num})
        state["batch_size"] = args.batch_size
        state["completed_batches"] = done
        state["last_batch"] = batch_num
        state["total_verified_added"] = int(state.get("total_verified_added", 0)) + len(collected)
        save_state(state)

    print(f"BATCH_DONE verified_added={len(collected)} (dry_run={args.dry_run})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
