#!/usr/bin/env python3
"""Database Manager — 15-Year Game Awards (2011-2026) Ingestion & Cross-Link.

Collects all game winners, nominees, and featured honors from:
  - Spike Video Game Awards / VGX (2011-2013)
  - The Game Awards (2014-2026)

Preserves console-exclusive entries explicitly (`pc_status="console_exclusive"`)
so `tga_port_watch.py` can periodically monitor for official or unofficial PC ports,
cross-links owned/wishlist titles to `data/games/games.json`, and infers GPU/PC
compatibility fields using `multi_site_games.py` helpers when Steam data is fetched.

Zero third-party dependencies (Python 3.10+ Standard Library only).
"""

from __future__ import annotations

import argparse
import datetime
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT_DIR / "data"
GAMES_DIR = DATA_DIR / "games"
AWARDS_JSON = GAMES_DIR / "game_awards.json"
GAMES_JSON = GAMES_DIR / "games.json"
BENCHMARKS_CSV = GAMES_DIR / "benchmarks.csv"
USER_AGENT = "DatabaseManager/1.1 (+https://github.com/Mostakim2005/database-manager)"

if str(ROOT_DIR / "src") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "src"))

from scrapers.multi_site_games import (  # noqa: E402
    _extract_steam_appid,
    _extract_steam_specs,
    infer_cpu_demand,
    infer_gpu_tier,
    map_steam_genre_and_setting,
    parse_install_gb,
    slugify_game_id,
)

# Categories whose primary nominees are people, teams, esports, or non-game media.
NON_GAME_CATEGORY_HINTS = (
    "developer of the year",
    "studio of the year",
    "esports",
    "e-sports",
    "content creator",
    "trending gamer",
    "best performance",
    "voice actor",
    "voice actress",
    "character of the year",
    "best adaptation",
    "gamer god",
    "industry icon",
    "global gaming citizens",
    "future class",
    "best user creation",
    "best song in a game",
)

# Categories where the primary italic link is a game (or DLC/ongoing game).
CONSOLE_ONLY_HINTS = (
    "best nintendo",
    "best wii",
    "best 3ds",
    "best handheld",
    "best ps3",
    "best ps4",
    "best xbox 360",
    "best mobile",
)

KNOWN_CONSOLE_EXCLUSIVE_TITLES = {
    "animal crossing: new horizons",
    "animal crossing: new leaf",
    "astro bot",
    "astro's playroom",
    "bayonetta 2",
    "bayonetta 3",
    "bloodborne",
    "death stranding 2: on the beach",
    "demon's souls",
    "donkey kong country: tropical freeze",
    "fire emblem awakening",
    "fire emblem engage",
    "fire emblem: fortune's weave",
    "fire emblem: three houses",
    "ghost of yōtei",
    "ghost of yotei",
    "gran turismo 7",
    "grand theft auto vi",
    "halo 5: guardians",
    "infamous second son",
    "luigi's mansion 3",
    "mario kart 8",
    "mario kart 8 deluxe",
    "mario + rabbids kingdom battle",
    "mario + rabbids sparks of hope",
    "marvel's wolverine",
    "metroid dread",
    "metroid prime remastered",
    "nintendo switch sports",
    "nintendo switch sports resort",
    "pokemon legends: arceus",
    "pokemon pokopia",
    "pokémon pokopia",
    "pokemon scarlet and violet",
    "rhythm heaven groove",
    "saros",
    "splatoon",
    "splatoon 2",
    "splatoon 3",
    "super mario 3d world",
    "super mario bros. wonder",
    "super mario maker",
    "super mario maker 2",
    "super mario odyssey",
    "super smash bros. for nintendo 3ds and wii u",
    "super smash bros. ultimate",
    "the legend of zelda: a link between worlds",
    "the legend of zelda: breath of the wild",
    "the legend of zelda: echoes of wisdom",
    "the legend of zelda: ocarina of time",
    "the legend of zelda: skyward sword",
    "the legend of zelda: tears of the kingdom",
    "unicorn overlord",
    "xenoblade chronicles 2",
    "xenoblade chronicles 3",
    "yoshi and the mysterious book",
}


def normalize_title_key(title: str) -> str:
    """Normalize a game title for cross-referencing and deduplication."""
    s = html.unescape(str(title or ""))
    s = s.replace("\u00a0", " ").replace("\u2019", "'").replace("\u2018", "'")
    s = re.sub(r"[™®©]", "", s)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def _fetch_wikitext(page: str, timeout: int = 20) -> str:
    url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
        {"action": "parse", "page": page, "prop": "wikitext", "format": "json"}
    )
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return str(((data.get("parse") or {}).get("wikitext") or {}).get("*") or "")


def _clean_wikitext_text(raw: str) -> str:
    """Strip MediaWiki templates, refs, comments, and formatting into plain text."""
    s = str(raw or "")
    s = re.sub(r"<!--.*?-->", "", s, flags=re.DOTALL)
    s = re.sub(r"<ref[^>]*/>", "", s, flags=re.IGNORECASE)
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", s, flags=re.IGNORECASE | re.DOTALL)
    s = re.sub(r"\{\{(?:efn|sfn|noteTag|cite [^}]*|double-dagger|dagger)[^}]*\}\}", "", s, flags=re.IGNORECASE)
    s = s.replace("&nbsp;", " ").replace("\u00a0", " ").replace("{{'}}", "'").replace("{{snd}}", " - ")
    # Unwrap {{color|black|...}} or {{lang|...|...}} keeping last pipe segment
    for _ in range(3):
        s = re.sub(r"\{\{(?:color|nowrap|small|abbr)\|[^|{}]*\|([^{}]*)\}\}", r"\1", s, flags=re.IGNORECASE)
    s = re.sub(r"\{\{[^{}]*\}\}", "", s)
    # [[Target|Display]] -> Display, [[Page]] -> Page
    s = re.sub(r"\[\[[^|\]]+\|([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\[\[([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"'{2,5}", "", s)
    s = re.sub(r"[‡†]", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return html.unescape(s)


def _extract_italic_title(raw_line: str) -> tuple[str, str]:
    """Extract italicized game title and trailing studio/developer text from a bullet line."""
    s = str(raw_line or "")
    s = re.sub(r"<!--.*?-->", "", s, flags=re.DOTALL)
    s = re.sub(r"<ref[^>]*/>", "", s, flags=re.IGNORECASE)
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", s, flags=re.IGNORECASE | re.DOTALL)
    s = s.replace("{{'}}", "'").replace("&nbsp;", " ").replace("\u00a0", " ")
    # Unwrap wikilinks before scanning italic quotes so inner ''...'' inside [[...|...]] never splits a link.
    s = re.sub(r"\[\[[^|\]]+\|([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\[\[([^\]]+)\]\]", r"\1", s)

    # Prefer ''...'' (possibly wrapped in '''...'''), ignoring triple-quotes around non-italic text.
    no_bold = s.replace("'''", "")
    m = re.search(r"''([^'\n]+(?:'[^'\n]+)*)''", no_bold)
    if m:
        title = _clean_wikitext_text(m.group(1)).strip(" :-–—")
        rest = _clean_wikitext_text(no_bold[m.end():]).strip(" :-–—,;")
        return title, rest

    cleaned = _clean_wikitext_text(s).lstrip("* ").strip()
    for sep in (" – ", " — ", " - ", ", "):
        if sep in cleaned:
            left, right = cleaned.split(sep, 1)
            return left.strip(), right.strip()
    return cleaned, ""


def _is_non_game_category(category: str) -> bool:
    low = category.lower()
    return any(h in low for h in NON_GAME_CATEGORY_HINTS)


def _is_featured_category(category: str) -> bool:
    low = category.lower()
    return any(h in low for h in ("honorary", "most anticipated", "icon", "featured", "hall of fame"))


def _split_wikitable_rows(table_text: str) -> list[str]:
    return re.split(r"\n\|-\s*(?:\n|$)", table_text)


def parse_tga_wikitext(wikitext: str, year: int) -> list[dict[str, Any]]:
    """Parse The Game Awards (2014-2026) wikitext into raw nomination rows."""
    rows: list[dict[str, Any]] = []
    sec_m = re.search(r"==\s*Winners and nominees\s*==", wikitext, flags=re.IGNORECASE)
    body = wikitext[sec_m.start():] if sec_m else wikitext
    # Stop at Multiple nominations summary section if present
    end_m = re.search(r"\n==+\s*(?:Games with multiple|Multiple nominations|References)\s*==+", body, flags=re.IGNORECASE)
    if end_m:
        body = body[: end_m.start()]

    for table_m in re.finditer(r"\{\|[^\n]*\n(.*?)\n\|\}", body, flags=re.DOTALL):
        table = table_m.group(1)
        headers: list[str] = []
        for tr in _split_wikitable_rows(table):
            lines = [
                ln.strip()
                for ln in tr.splitlines()
                if ln.strip() and not ln.strip().startswith("|-")
            ]
            if not lines:
                continue
            if all(ln.startswith("!") for ln in lines):
                headers = []
                for ln in lines:
                    for raw_hdr in ln.lstrip("!").split("!!"):
                        hdr_txt = raw_hdr.strip()
                        m_style = re.match(
                            r'^[^|\[\]]*\b(?:style|width|scope|colspan)\b[^|]*\|(.*)$',
                            hdr_txt,
                            flags=re.IGNORECASE,
                        )
                        if m_style:
                            hdr_txt = m_style.group(1)
                        headers.append(_clean_wikitext_text(hdr_txt))
                continue

            # Parse cell blocks starting with '| ' or '|valign...' (and any leading '!' header lines)
            cells: list[list[str]] = []
            cur_cell: list[str] | None = None
            inline_headers: list[str] = []
            for ln in lines:
                if ln.startswith("!"):
                    for raw_hdr in ln.lstrip("!").split("!!"):
                        hdr_txt = re.sub(
                            r'^[^|\[\]]*\b(?:style|width|scope|colspan)\b[^|]*\|',
                            "",
                            raw_hdr.strip(),
                            flags=re.IGNORECASE,
                        )
                        inline_headers.append(_clean_wikitext_text(hdr_txt))
                    continue
                if inline_headers:
                    headers = inline_headers
                    inline_headers = []
                if ln.startswith("|"):
                    cell_hdr = ln.lstrip("|").strip()
                    if re.match(r'^(?:valign|align|style|width)\b', cell_hdr, flags=re.IGNORECASE) and "|" in cell_hdr:
                        cell_hdr = cell_hdr.split("|", 1)[1].strip()
                    cur_cell = []
                    if cell_hdr:
                        cur_cell.append(cell_hdr)
                    cells.append(cur_cell)
                elif cur_cell is not None:
                    cur_cell.append(ln)
            if inline_headers and not cells:
                headers = inline_headers

            if not headers or not cells:
                continue
            for idx, cell_lines in enumerate(cells):
                category = headers[idx] if idx < len(headers) else headers[-1]
                if not category or _is_non_game_category(category):
                    continue
                is_feat_cat = _is_featured_category(category)
                for raw_ln in cell_lines:
                    if not raw_ln.startswith("*"):
                        continue
                    is_winner = (
                        not raw_ln.startswith("**")
                        or "{{double-dagger}}" in raw_ln.lower()
                        or "‡" in raw_ln
                    )
                    title, studio = _extract_italic_title(raw_ln)
                    if not title or len(title) < 2:
                        continue
                    # Skip non-italicized person/company entries in mixed honorary categories
                    if "''" not in raw_ln and "honorary" in category.lower():
                        continue
                    result = "winner" if is_winner else ("featured" if is_feat_cat else "nominee")
                    rows.append(
                        {
                            "event": "TGA",
                            "year": year,
                            "category": category,
                            "game_title": title,
                            "studio": studio,
                            "result": result,
                        }
                    )
    return rows


def parse_spike_vga_wikitext(wikitext: str, target_years: tuple[int, ...] = (2011, 2012, 2013)) -> list[dict[str, Any]]:
    """Parse Spike Video Game Awards / VGX (2011-2013) tables."""
    rows: list[dict[str, Any]] = []
    for year in target_years:
        sec_m = re.search(rf"===\s*{year}\s+awards\s*===", wikitext, flags=re.IGNORECASE)
        if not sec_m:
            continue
        sub = wikitext[sec_m.end():]
        next_sec = re.search(r"\n==+\s*\d{4}\s+awards\s*==+", sub, flags=re.IGNORECASE)
        if next_sec:
            sub = sub[: next_sec.start()]
        tbl_m = re.search(r"\{\|[^\n]*\n(.*?)\n\|\}", sub, flags=re.DOTALL)
        if not tbl_m:
            continue

        for tr in _split_wikitable_rows(tbl_m.group(1)):
            lines = [ln.strip() for ln in tr.splitlines() if ln.strip()]
            if not lines or all(ln.startswith("!") for ln in lines):
                continue
            # Split by top-level cell separators (|| or leading |)
            joined = "\n".join(lines)
            # Normalize leading cell '|' and inline '||'
            cells_raw: list[str] = []
            for part in re.split(r"(?:^|\n)\|(?!\|)", joined):
                part = part.strip()
                if not part:
                    continue
                if "||" in part:
                    cells_raw.extend([p.strip() for p in part.split("||")])
                else:
                    cells_raw.append(part)
            if len(cells_raw) < 2:
                continue
            category = _clean_wikitext_text(cells_raw[0])
            if not category or _is_non_game_category(category):
                continue
            is_feat_cat = _is_featured_category(category)

            winner_raw = cells_raw[1]
            nominees_raw = cells_raw[2] if len(cells_raw) > 2 else ""

            w_title, w_studio = _extract_italic_title(winner_raw)
            if w_title and w_title.upper() != "N/A" and "''" in winner_raw:
                rows.append(
                    {
                        "event": "Spike VGA",
                        "year": year,
                        "category": category,
                        "game_title": w_title,
                        "studio": w_studio,
                        "result": "winner",
                    }
                )

            if nominees_raw and nominees_raw.strip().upper() != "N/A":
                for n_ln in nominees_raw.splitlines():
                    n_ln = n_ln.strip()
                    if not n_ln.startswith("*"):
                        continue
                    n_title, n_studio = _extract_italic_title(n_ln)
                    if n_title and "''" in n_ln:
                        rows.append(
                            {
                                "event": "Spike VGA",
                                "year": year,
                                "category": category,
                                "game_title": n_title,
                                "studio": n_studio,
                                "result": "featured" if is_feat_cat else "nominee",
                            }
                        )
    return rows


def aggregate_award_entries(
    raw_rows: list[dict[str, Any]],
    existing_awards: list[dict[str, Any]] | None = None,
    games_catalog: list[dict[str, Any]] | None = None,
    benchmarked_game_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Aggregate per-category award rows into one canonical record per (year, game)."""
    prev_by_id: dict[str, dict[str, Any]] = {
        str(r["id"]): r for r in (existing_awards or []) if isinstance(r, dict) and r.get("id")
    }
    catalog_by_title: dict[str, dict[str, Any]] = {}
    catalog_by_appid: dict[int, dict[str, Any]] = {}
    for g in games_catalog or []:
        if not isinstance(g, dict):
            continue
        tkey = normalize_title_key(str(g.get("name", "")))
        if tkey:
            catalog_by_title[tkey] = g
        appid = _extract_steam_appid(g)
        if appid:
            catalog_by_appid[appid] = g

    grouped: dict[str, dict[str, Any]] = {}
    for row in raw_rows:
        year = int(row["year"])
        event = str(row["event"])
        title = str(row["game_title"]).strip()
        slug = slugify_game_id(title)
        rec_id = f"{'tga' if event == 'TGA' else 'vga'}-{year}-{slug}"

        if rec_id not in grouped:
            prev = prev_by_id.get(rec_id, {})
            tkey = normalize_title_key(title)
            matched_cat = catalog_by_title.get(tkey)
            if matched_cat is None and prev.get("steam_app_id"):
                matched_cat = catalog_by_appid.get(int(prev["steam_app_id"]))

            is_console_only = tkey in KNOWN_CONSOLE_EXCLUSIVE_TITLES
            pc_status = str(prev.get("pc_status") or "")
            if not pc_status:
                if matched_cat is not None:
                    pc_status = "native_pc"
                elif is_console_only:
                    pc_status = "console_exclusive"
                else:
                    pc_status = "native_pc"

            cat_id = matched_cat.get("id") if matched_cat else prev.get("catalog_game_id")
            has_bench = bool(cat_id and benchmarked_game_ids and cat_id in benchmarked_game_ids)

            grouped[rec_id] = {
                "id": rec_id,
                "event": event,
                "year": year,
                "game_title": title,
                "studio": str(row.get("studio") or prev.get("studio") or ""),
                "wins": [],
                "nominations": [],
                "featured_in": [],
                "result": "nominee",
                "goty_status": "nominee",
                "platforms": list(prev.get("platforms") or (["PC"] if pc_status != "console_exclusive" else ["Console"])),
                "pc_status": pc_status,
                "port_notes": str(prev.get("port_notes") or ""),
                "port_sources": list(prev.get("port_sources") or []),
                "port_last_checked": prev.get("port_last_checked"),
                "steam_app_id": prev.get("steam_app_id") or (_extract_steam_appid(matched_cat) if matched_cat else None),
                "catalog_game_id": cat_id,
                "catalog_ownership": matched_cat.get("ownership") if matched_cat else None,
                "hasBenchmarks": has_bench,
                "genre": (matched_cat.get("genre") if matched_cat else prev.get("genre")) or "action-adventure",
                "setting": (matched_cat.get("setting") if matched_cat else prev.get("setting")) or "realistic-modern",
                "priceModel": (matched_cat.get("priceModel") if matched_cat else prev.get("priceModel")) or ("paid" if pc_status != "console_exclusive" else None),
                "priceUsd": matched_cat.get("priceUsd") if matched_cat else prev.get("priceUsd"),
                "installGB": matched_cat.get("installGB") if matched_cat else prev.get("installGB"),
                "cpuDemand": matched_cat.get("cpuDemand") if matched_cat else prev.get("cpuDemand"),
                "gpuMinTier": matched_cat.get("gpuMinTier") if matched_cat else prev.get("gpuMinTier"),
                "gpuRecTier": matched_cat.get("gpuRecTier") if matched_cat else prev.get("gpuRecTier"),
                "specs": matched_cat.get("specs") if matched_cat else prev.get("specs"),
                "steamUrl": prev.get("steamUrl") or (f"https://store.steampowered.com/app/{_extract_steam_appid(matched_cat)}/" if (matched_cat and _extract_steam_appid(matched_cat)) else None),
                "currentPlayers": prev.get("currentPlayers"),
                "reviewScorePct": prev.get("reviewScorePct"),
                "reviewCount": prev.get("reviewCount"),
            }

        rec = grouped[rec_id]
        cat = str(row["category"]).strip()
        if not rec["studio"] and row.get("studio"):
            rec["studio"] = str(row["studio"])
        res = str(row["result"])
        if res == "winner":
            if cat not in rec["wins"]:
                rec["wins"].append(cat)
        elif res == "featured":
            if cat not in rec["featured_in"]:
                rec["featured_in"].append(cat)
        else:
            if cat not in rec["nominations"]:
                rec["nominations"].append(cat)

        if any(h in cat.lower() for h in CONSOLE_ONLY_HINTS) and not rec["catalog_game_id"]:
            if not any(p == "PC" for p in rec["platforms"]):
                rec["pc_status"] = "console_exclusive"

    out: list[dict[str, Any]] = []
    for rec in grouped.values():
        if rec["wins"]:
            rec["result"] = "winner"
        elif rec["nominations"]:
            rec["result"] = "nominee"
        else:
            rec["result"] = "featured"

        goty_won = any("game of the year" in w.lower() for w in rec["wins"])
        goty_nom = any("game of the year" in n.lower() for n in rec["nominations"])
        if goty_won:
            rec["goty_status"] = "goty_winner"
        elif goty_nom:
            rec["goty_status"] = "goty_nominee"
        elif rec["wins"]:
            rec["goty_status"] = "other_winner"
        elif rec["nominations"]:
            rec["goty_status"] = "nominee"
        else:
            rec["goty_status"] = "featured"
        out.append(rec)

    out.sort(key=lambda r: (-int(r["year"]), 0 if r["goty_status"] == "goty_winner" else 1, -len(r["wins"]), r["game_title"].lower()))
    return out


def _http_get_json(url: str, timeout: int = 12) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def enrich_award_record_from_steam(rec: dict[str, Any], country: str = "bd", delay: float = 1.6) -> bool:
    """Resolve Steam AppID via exact storesearch and hydrate GPU/PC specs + review/player telemetry."""
    title = rec["game_title"]
    appid = rec.get("steam_app_id")
    if not appid:
        s_url = "https://store.steampowered.com/api/storesearch/?" + urllib.parse.urlencode(
            {"term": title, "l": "english", "cc": country}
        )
        s_res = _http_get_json(s_url) or {}
        items = s_res.get("items") or []
        norm_t = normalize_title_key(title)
        for it in items:
            if normalize_title_key(str(it.get("name", ""))) == norm_t:
                appid = int(it["id"])
                break
        # Strictly do NOT blindly accept items[0] if normalized titles differ (prevents sequel/bundle traps)
        if not appid:
            if normalize_title_key(title) in KNOWN_CONSOLE_EXCLUSIVE_TITLES:
                rec["pc_status"] = "console_exclusive"
                rec["platforms"] = ["Console"]
                rec["priceModel"] = None
            return False
        rec["steam_app_id"] = appid

    rec["steamUrl"] = f"https://store.steampowered.com/app/{appid}/"
    if rec.get("pc_status") == "console_exclusive":
        rec["pc_status"] = "official_pc_port"
    if "PC" not in rec.get("platforms", []):
        rec.setdefault("platforms", []).append("PC")

    time.sleep(delay)
    details = _http_get_json(f"https://store.steampowered.com/api/appdetails?appids={appid}&cc={country}&l=en") or {}
    block = details.get(str(appid), {}) if isinstance(details, dict) else {}
    if block.get("success") and isinstance(block.get("data"), dict):
        d = block["data"]
        is_free = bool(d.get("is_free"))
        po = d.get("price_overview") or {}
        rec["priceModel"] = "f2p" if is_free else "paid"
        if po and not is_free:
            rec["priceUsd"] = round((po.get("final", po.get("initial", 0)) or 0) / 100.0, 2)
        elif is_free:
            rec["priceUsd"] = 0.0

        steam_genres = [str(g.get("description")) for g in d.get("genres", []) if g.get("description")]
        mapped_genre, mapped_setting = map_steam_genre_and_setting(title, steam_genres, [])
        if not rec.get("catalog_game_id"):
            rec["genre"] = mapped_genre
            rec["setting"] = mapped_setting

        pc_req = d.get("pc_requirements") or {}
        min_s = _extract_steam_specs(pc_req.get("minimum") if isinstance(pc_req, dict) else "")
        rec_s = _extract_steam_specs(pc_req.get("recommended") if isinstance(pc_req, dict) else "")
        if min_s or rec_s:
            min_gpu = min_s.get("gpu", "Unknown GPU")
            rec_gpu = rec_s.get("gpu", min_gpu)
            install_gb = parse_install_gb(rec_s.get("storage") or min_s.get("storage"), default=25.0)
            g_min = infer_gpu_tier(min_gpu, default=2.5)
            g_rec = max(g_min, infer_gpu_tier(rec_gpu, default=max(4.0, g_min + 1.5)))
            cpu_dem = infer_cpu_demand(rec_s.get("cpu") or min_s.get("cpu"), rec["genre"], install_gb)
            rec["installGB"] = install_gb
            rec["gpuMinTier"] = g_min
            rec["gpuRecTier"] = g_rec
            rec["cpuDemand"] = cpu_dem
            rec["specs"] = {
                "min": {
                    "cpu": min_s.get("cpu", "Quad-core CPU"),
                    "gpu": min_gpu,
                    "ram": min_s.get("ram", "8 GB"),
                    "storage": min_s.get("storage", f"{int(install_gb)} GB"),
                    "os": min_s.get("os", "Windows 10 64-bit"),
                },
                "rec": {
                    "cpu": rec_s.get("cpu", min_s.get("cpu", "6-core CPU")),
                    "gpu": rec_gpu,
                    "ram": rec_s.get("ram", min_s.get("ram", "16 GB")),
                    "storage": rec_s.get("storage", min_s.get("storage", f"{int(install_gb)} GB")),
                    "os": rec_s.get("os", "Windows 10 64-bit"),
                },
            }

    pl = _http_get_json(f"https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/?appid={appid}") or {}
    resp = pl.get("response", {}) if isinstance(pl, dict) else {}
    if resp.get("result") == 1:
        rec["currentPlayers"] = int(resp.get("player_count", 0))

    rev = _http_get_json(f"https://store.steampowered.com/appreviews/{appid}?json=1&language=all&purchase_type=all&num_per_page=0") or {}
    qs = rev.get("query_summary") or {}
    if qs.get("total_reviews"):
        tot = int(qs["total_reviews"])
        pos = int(qs.get("total_positive", 0))
        rec["reviewCount"] = tot
        rec["reviewScorePct"] = round((pos / tot) * 100)
    return True


def _load_benchmarked_ids() -> set[str]:
    if not BENCHMARKS_CSV.exists():
        return set()
    ids: set[str] = set()
    for ln in BENCHMARKS_CSV.read_text(encoding="utf-8").splitlines()[1:]:
        parts = ln.split(",")
        if parts and parts[0].strip():
            ids.add(parts[0].strip())
    return ids


def _offline_fixture_rows() -> list[dict[str, Any]]:
    return [
        {"event": "Spike VGA", "year": 2011, "category": "Game of the Year", "game_title": "The Elder Scrolls V: Skyrim", "studio": "Bethesda Game Studios", "result": "winner"},
        {"event": "TGA", "year": 2015, "category": "Game of the Year", "game_title": "The Witcher 3: Wild Hunt", "studio": "CD Projekt Red", "result": "winner"},
        {"event": "TGA", "year": 2015, "category": "Game of the Year", "game_title": "Bloodborne", "studio": "FromSoftware", "result": "nominee"},
        {"event": "TGA", "year": 2023, "category": "Game of the Year", "game_title": "Baldur's Gate 3", "studio": "Larian Studios", "result": "winner"},
        {"event": "TGA", "year": 2024, "category": "Game of the Year", "game_title": "Astro Bot", "studio": "Team Asobi", "result": "winner"},
        {"event": "TGA", "year": 2025, "category": "Game of the Year", "game_title": "Clair Obscur: Expedition 33", "studio": "Sandfall Interactive", "result": "winner"},
        {"event": "TGA", "year": 2026, "category": "Game of the Year", "game_title": "Grand Theft Auto VI", "studio": "Rockstar Games", "result": "winner"},
    ]


def collect_all_awards(years: list[int] | None = None, offline: bool = False) -> list[dict[str, Any]]:
    """Fetch and parse 2011-2026 awards across Spike VGA/VGX and The Game Awards."""
    target_years = years or list(range(2011, 2027))
    raw_rows: list[dict[str, Any]] = []
    if offline:
        raw_rows = _offline_fixture_rows()
    else:
        vga_years = tuple(y for y in target_years if y in (2011, 2012, 2013))
        if vga_years:
            vga_wt = _fetch_wikitext("Spike_Video_Game_Awards")
            raw_rows.extend(parse_spike_vga_wikitext(vga_wt, target_years=vga_years))
        for y in target_years:
            if y >= 2014:
                tga_wt = _fetch_wikitext(f"The_Game_Awards_{y}")
                raw_rows.extend(parse_tga_wikitext(tga_wt, year=y))

    existing = json.loads(AWARDS_JSON.read_text(encoding="utf-8")) if AWARDS_JSON.exists() else []
    games_cat = json.loads(GAMES_JSON.read_text(encoding="utf-8")) if GAMES_JSON.exists() else []
    b_ids = _load_benchmarked_ids()
    return aggregate_award_entries(raw_rows, existing_awards=existing, games_catalog=games_cat, benchmarked_game_ids=b_ids)


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest 15 years of Game Awards (2011-2026) into Database Manager")
    parser.add_argument("--dry-run", action="store_true", help="Preview counts without writing files (default if --apply omitted)")
    parser.add_argument("--apply", action="store_true", help="Write data/games/game_awards.json")
    parser.add_argument("--offline", action="store_true", help="Use offline test fixtures")
    parser.add_argument("--enrich-steam", action="store_true", help="Resolve Steam AppIDs, GPU specs, CCU, and reviews")
    parser.add_argument("--limit", type=int, default=40, help="Max Steam enrichment calls per run (resumable)")
    parser.add_argument("--country", default="bd", help="Steam country code (default: bd)")
    args = parser.parse_args()

    records = collect_all_awards(offline=args.offline)
    if args.enrich_steam and not args.offline:
        enriched = 0
        for rec in records:
            if enriched >= args.limit:
                break
            if rec.get("pc_status") == "console_exclusive" and not rec.get("steam_app_id"):
                continue
            if rec.get("specs") and rec.get("steam_app_id"):
                continue
            if enrich_award_record_from_steam(rec, country=args.country):
                enriched += 1
                print(f"  [Steam {enriched}/{args.limit}] {rec['year']} {rec['game_title']} -> appid={rec.get('steam_app_id')} gpuMin={rec.get('gpuMinTier')}")
            if args.apply and enriched > 0 and enriched % 15 == 0:
                AWARDS_JSON.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    winners = sum(1 for r in records if r["result"] == "winner")
    nominees = sum(1 for r in records if r["result"] == "nominee")
    console_ex = sum(1 for r in records if r["pc_status"] == "console_exclusive")
    linked = sum(1 for r in records if r.get("catalog_game_id"))
    print(f"Game Awards (2011-2026): {len(records)} unique game-year entries | winners={winners}, nominees={nominees}, console_exclusive={console_ex}, linked_to_catalog={linked}")

    if args.apply:
        AWARDS_JSON.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Wrote {AWARDS_JSON}")


if __name__ == "__main__":
    main()
