#!/usr/bin/env python3
"""Database Manager — Game Awards Console-Exclusive PC Port Watcher.

Periodically checks `console_exclusive` entries in `data/games/game_awards.json`
to detect newly released or announced:
  1. Official PC ports (via Steam Storesearch exact match & PCGamingWiki Cargo API)
  2. Unofficial / fan / decompilation PC ports (via PCGamingWiki + optional Tavily
     Search API when `TAVILY_API_KEY` is configured, or Wikipedia fallback via
     `scrapers.base.fetch_with_fallback`).

Zero third-party dependencies (Python 3.10+ Standard Library only).
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT_DIR / "data"
AWARDS_JSON = DATA_DIR / "games" / "game_awards.json"
USER_AGENT = "DatabaseManager/1.1 (+https://github.com/Mostakim2005/database-manager)"

if str(ROOT_DIR / "src") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "src"))

from scrapers.base import fetch_with_fallback  # noqa: E402
from scrapers.tga_ingest import enrich_award_record_from_steam, normalize_title_key  # noqa: E402

UNOFFICIAL_PORT_HINTS = (
    "decompilation",
    "unofficial pc port",
    "fan port",
    "pc port",
    "recompilation",
    "ship of harkinian",
    "opengoal",
    "shadps4",
    "static recompilation",
)

OFFICIAL_PC_HINTS = (
    "coming to pc",
    "released for windows",
    "released on pc",
    "pc version",
    "steam page",
    "epic games store",
)


def _http_get_json(url: str, timeout: int = 12) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _check_steam_exact(title: str, country: str = "bd") -> dict[str, Any] | None:
    url = "https://store.steampowered.com/api/storesearch/?" + urllib.parse.urlencode(
        {"term": title, "l": "english", "cc": country}
    )
    res = _http_get_json(url) or {}
    norm_target = normalize_title_key(title)
    for item in res.get("items") or []:
        if normalize_title_key(str(item.get("name", ""))) == norm_target:
            appid = int(item["id"])
            return {
                "status": "official_pc_port",
                "steam_app_id": appid,
                "source": "Steam Store",
                "url": f"https://store.steampowered.com/app/{appid}/",
                "note": f"Found exact Steam Store listing (AppID {appid}).",
            }
    return None


def _check_pcgamingwiki(title: str) -> dict[str, Any] | None:
    safe_title = title.replace("'", "''")
    url = "https://www.pcgamingwiki.com/w/api.php?" + urllib.parse.urlencode(
        {
            "action": "cargoquery",
            "tables": "Infobox_game",
            "fields": "Infobox_game._pageName=Page,Infobox_game.Steam_AppID=SteamAppID,Infobox_game.Released=Released",
            "where": f"Infobox_game._pageName='{safe_title}'",
            "format": "json",
        }
    )
    res = _http_get_json(url) or {}
    rows = res.get("cargoquery") or []
    if not rows:
        return None
    row = (rows[0] or {}).get("title") or {}
    page = str(row.get("Page") or title).replace(" ", "_")
    steam_raw = str(row.get("SteamAppID") or "").strip()
    appid = int(steam_raw) if steam_raw.isdigit() else None
    released = str(row.get("Released") or "").strip()
    return {
        "status": "official_pc_port",
        "steam_app_id": appid,
        "source": "PCGamingWiki",
        "url": f"https://www.pcgamingwiki.com/wiki/{urllib.parse.quote(page)}",
        "note": f"PCGamingWiki page found (Released: {released or 'listed'}).",
    }


def _check_tavily_or_web(title: str, tavily_api_key: str | None = None) -> dict[str, Any] | None:
    api_key = (tavily_api_key or os.environ.get("TAVILY_API_KEY") or "").strip()
    if api_key:
        payload = json.dumps(
            {
                "api_key": api_key,
                "query": f'"{title}" ("official PC port" OR "unofficial PC port" OR "decompilation" OR "Steam release")',
                "search_depth": "basic",
                "max_results": 5,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.tavily.com/search",
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for r in data.get("results") or []:
                blob = f"{r.get('title', '')} {r.get('content', '')}".lower()
                if title.lower().split(":")[0] not in blob:
                    continue
                if any(h in blob for h in UNOFFICIAL_PORT_HINTS):
                    return {
                        "status": "unofficial_pc_port",
                        "source": "Tavily Web Search",
                        "url": str(r.get("url") or ""),
                        "note": str(r.get("title") or "Unofficial PC port signal detected"),
                    }
                if any(h in blob for h in OFFICIAL_PC_HINTS):
                    return {
                        "status": "official_pc_port",
                        "source": "Tavily Web Search",
                        "url": str(r.get("url") or ""),
                        "note": str(r.get("title") or "Official PC release signal detected"),
                    }
        except Exception:
            pass

    # Stdlib / multi-tier fallback: check Wikipedia REST summary for Windows/PC mentions
    slug = urllib.parse.quote(title.replace(" ", "_"))
    wiki_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}"
    res = fetch_with_fallback(wiki_url, timeout=10)
    if res.ok and res.content:
        try:
            summary = json.loads(res.content)
            extract = str(summary.get("extract") or "").lower()
            if "microsoft windows" in extract or "windows pc" in extract or "ported to windows" in extract:
                return {
                    "status": "official_pc_port",
                    "source": "Wikipedia Summary",
                    "url": str((summary.get("content_urls") or {}).get("desktop", {}).get("page") or wiki_url),
                    "note": "Wikipedia summary mentions Microsoft Windows / PC release.",
                }
        except Exception:
            pass
    return None


def check_single_title_port(
    rec: dict[str, Any],
    country: str = "bd",
    tavily_api_key: str | None = None,
    offline: bool = False,
) -> dict[str, Any] | None:
    """Evaluate one console-exclusive Game Awards entry for official or unofficial PC ports."""
    title = str(rec.get("game_title") or "").strip()
    if not title:
        return None
    if offline:
        if normalize_title_key(title) == "the legend of zelda: ocarina of time":
            return {
                "status": "unofficial_pc_port",
                "source": "Offline Fixture",
                "url": "https://www.shipofharkinian.com/",
                "note": "Ship of Harkinian unofficial PC decompilation port (offline fixture).",
            }
        return None

    hit = _check_steam_exact(title, country=country)
    if hit:
        return hit
    hit = _check_pcgamingwiki(title)
    if hit:
        return hit
    return _check_tavily_or_web(title, tavily_api_key=tavily_api_key)


def scan_console_exclusives(
    records: list[dict[str, Any]],
    limit: int = 25,
    country: str = "bd",
    include_unofficial: bool = False,
    offline: bool = False,
    enrich_steam_ports: bool = True,
    progress_cb: Callable[[int, int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Scan console-exclusive award entries and return summary of newly detected ports."""
    targets = [
        r for r in records
        if r.get("pc_status") == "console_exclusive"
        or (include_unofficial and r.get("pc_status") == "unofficial_pc_port")
    ]
    targets = targets[: max(1, limit)] if limit > 0 else targets
    total = len(targets)
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    transitions: list[dict[str, Any]] = []
    checked = 0

    for idx, rec in enumerate(targets, start=1):
        if cancel_check and cancel_check():
            break
        title = str(rec.get("game_title") or "")
        if progress_cb:
            progress_cb(idx, total, f"Checking PC port availability: {title}")

        prev_status = rec.get("pc_status", "console_exclusive")
        hit = check_single_title_port(rec, country=country, offline=offline)
        rec["port_last_checked"] = now_iso
        checked += 1

        if hit and hit.get("status") != prev_status:
            rec["pc_status"] = hit["status"]
            rec["port_notes"] = str(hit.get("note") or "")
            src_entry = {"source": hit.get("source", "Web"), "url": hit.get("url", "")}
            existing_urls = {s.get("url") for s in rec.get("port_sources") or [] if isinstance(s, dict)}
            if src_entry["url"] and src_entry["url"] not in existing_urls:
                rec.setdefault("port_sources", []).append(src_entry)
            if hit.get("steam_app_id"):
                rec["steam_app_id"] = int(hit["steam_app_id"])
                if enrich_steam_ports and not offline:
                    enrich_award_record_from_steam(rec, country=country)
            transitions.append(
                {
                    "id": rec["id"],
                    "year": rec["year"],
                    "game_title": title,
                    "from": prev_status,
                    "to": hit["status"],
                    "note": rec["port_notes"],
                    "url": src_entry["url"],
                }
            )

    return {
        "checked": checked,
        "total_targets": total,
        "transitions_count": len(transitions),
        "transitions": transitions,
        "checked_at": now_iso,
    }


_PORT_LOCK = threading.Lock()
_PORT_CANCEL = threading.Event()
_PORT_STATE: dict[str, Any] = {
    "running": False,
    "done": 0,
    "total": 0,
    "message": "Idle",
    "transitions_count": 0,
    "last_summary": None,
    "error": "",
}


def get_port_watch_status() -> dict[str, Any]:
    with _PORT_LOCK:
        return dict(_PORT_STATE)


def cancel_background_port_watch() -> dict[str, Any]:
    _PORT_CANCEL.set()
    with _PORT_LOCK:
        _PORT_STATE["message"] = "Cancelling port check..."
        return dict(_PORT_STATE)


def start_background_port_watch(limit: int = 25, country: str = "bd", include_unofficial: bool = False) -> dict[str, Any]:
    """Start async background scan of console-exclusive Game Awards entries for PC ports."""
    with _PORT_LOCK:
        if _PORT_STATE["running"]:
            raise RuntimeError("Port watch scan is already running.")
        _PORT_CANCEL.clear()
        _PORT_STATE.update(
            {
                "running": True,
                "done": 0,
                "total": 0,
                "message": "Starting PC port check...",
                "transitions_count": 0,
                "error": "",
            }
        )

    def _progress(done: int, total: int, msg: str) -> None:
        with _PORT_LOCK:
            _PORT_STATE["done"] = done
            _PORT_STATE["total"] = total
            _PORT_STATE["message"] = msg

    def _worker() -> None:
        try:
            records = json.loads(AWARDS_JSON.read_text(encoding="utf-8")) if AWARDS_JSON.exists() else []
            summary = scan_console_exclusives(
                records,
                limit=limit,
                country=country,
                include_unofficial=include_unofficial,
                progress_cb=_progress,
                cancel_check=_PORT_CANCEL.is_set,
            )
            if AWARDS_JSON.exists() and summary.get("checked", 0) > 0:
                AWARDS_JSON.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                import db_export
                db_export.compile_separated_domains()
            with _PORT_LOCK:
                _PORT_STATE["transitions_count"] = summary.get("transitions_count", 0)
                _PORT_STATE["last_summary"] = summary
                _PORT_STATE["message"] = (
                    f"Checked {summary['checked']} console-exclusive title(s); "
                    f"found {summary['transitions_count']} PC port update(s)."
                )
        except Exception as exc:
            with _PORT_LOCK:
                _PORT_STATE["error"] = str(exc)
                _PORT_STATE["message"] = f"Port check error: {exc}"
        finally:
            with _PORT_LOCK:
                _PORT_STATE["running"] = False

    threading.Thread(target=_worker, daemon=True).start()
    return get_port_watch_status()


def main() -> None:
    parser = argparse.ArgumentParser(description="Check console-exclusive Game Awards entries for official/unofficial PC ports")
    parser.add_argument("--dry-run", action="store_true", help="Preview port transitions without saving")
    parser.add_argument("--apply", action="store_true", help="Persist detected port updates to game_awards.json")
    parser.add_argument("--offline", action="store_true", help="Run with offline fixture matching")
    parser.add_argument("--limit", type=int, default=25, help="Max titles to check per run")
    parser.add_argument("--country", default="bd", help="Steam region code (default: bd)")
    args = parser.parse_args()

    if not AWARDS_JSON.exists():
        print(f"Missing {AWARDS_JSON}; run tga_ingest.py --apply first.", file=sys.stderr)
        sys.exit(1)

    records = json.loads(AWARDS_JSON.read_text(encoding="utf-8"))
    summary = scan_console_exclusives(records, limit=args.limit, country=args.country, offline=args.offline)
    print(f"Checked {summary['checked']}/{summary['total_targets']} console-exclusive titles -> {summary['transitions_count']} port transition(s).")
    for tr in summary["transitions"]:
        print(f"  [PORT] {tr['year']} {tr['game_title']}: {tr['from']} -> {tr['to']} ({tr['note']})")

    if args.apply:
        AWARDS_JSON.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Updated {AWARDS_JSON}")


if __name__ == "__main__":
    main()
