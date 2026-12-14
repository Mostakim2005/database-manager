#!/usr/bin/env python3
"""Database Manager — Steam Deal Radar (BD/USD, Category-Aware Health & Friend Tagging).

Collects Steam discounts and Free-to-Keep giveaways across CheapShark, IsThereAnyDeal
API v2, and Steam public endpoints; caches slow-changing Steam appdetails in SQLite;
evaluates user-editable rule profiles (`data/games/deal_profiles.json`); tags friend
library ownership (`data/games/friends_local.json` or `FRIENDS_JSON`); cross-links
15-year Game Awards + 8-GPU Vega 7 compatibility; and optionally sends a daily
Telegram Bot digest.

Zero third-party dependencies (Python 3.10+ Standard Library only).
"""

from __future__ import annotations

import argparse
import datetime
import html
import json
import os
import re
import sqlite3
import statistics
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT_DIR / "data"
GAMES_DIR = DATA_DIR / "games"
DEAL_PROFILES_JSON = GAMES_DIR / "deal_profiles.json"
FRIENDS_LOCAL_JSON = GAMES_DIR / "friends_local.json"
DEALS_CACHE_DB = GAMES_DIR / "deals_cache.sqlite"
DEALS_LIVE_CACHE = GAMES_DIR / "deals_live_cache.json"
DEALS_PUBLIC_SNAPSHOT = GAMES_DIR / "deals_public_snapshot.json"
SEEN_DEALS_JSON = GAMES_DIR / "seen_deals.json"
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
)

PLAY_MODE_LABELS = {
    "single-player": "Single-player",
    "online co-op": "Online Co-op",
    "co-op": "Co-op",
    "lan co-op": "LAN Co-op",
    "shared/split screen co-op": "Local Co-op",
    "local co-op": "Local Co-op",
    "pvp": "PvP",
    "online pvp": "Online PvP",
    "lan pvp": "LAN PvP",
    "mmo": "MMO",
}


def validate_deal_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """Validate declarative deal_profiles.json structure before saving or evaluating."""
    if not isinstance(cfg, dict):
        raise ValueError("Config must be a JSON object.")
    glob = cfg.get("globals")
    profiles = cfg.get("profiles")
    if not isinstance(glob, dict):
        raise ValueError("Config missing 'globals' object.")
    if not isinstance(profiles, list) or not profiles:
        raise ValueError("Config 'profiles' must be a non-empty list.")

    country = str(glob.get("country") or "BD").strip().upper()
    if len(country) != 2:
        raise ValueError("globals.country must be a 2-letter ISO code (e.g. BD, US).")
    max_price = float(glob.get("max_price_usd", 20.0))
    min_disc = int(glob.get("min_discount_pct", 50))
    if max_price < 0 or min_disc < 0 or min_disc > 100:
        raise ValueError("globals.max_price_usd must be >= 0 and min_discount_pct must be 0..100.")

    seen_ids: set[str] = set()
    for p in profiles:
        if not isinstance(p, dict):
            raise ValueError("Each profile must be an object.")
        pid = str(p.get("id") or "").strip()
        label = str(p.get("label") or "").strip()
        if not pid or not label:
            raise ValueError("Each profile requires non-empty 'id' and 'label'.")
        if pid in seen_ids:
            raise ValueError(f"Duplicate profile id: {pid}")
        seen_ids.add(pid)
        if not isinstance(p.get("match"), dict) or not isinstance(p.get("rules"), dict):
            raise ValueError(f"Profile '{pid}' must contain 'match' and 'rules' objects.")
        rules = p["rules"]
        for key in ("min_overall_review_pct", "min_recent_review_pct"):
            v = int(rules.get(key, 0))
            if v < 0 or v > 100:
                raise ValueError(f"Profile '{pid}' {key} must be 0..100.")
        if float(rules.get("min_retention_ratio", 0.0)) < 0:
            raise ValueError(f"Profile '{pid}' min_retention_ratio must be >= 0.")
    return cfg


def load_deal_config(path: Path = DEAL_PROFILES_JSON) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return validate_deal_config(raw)


def save_deal_config(cfg: dict[str, Any], path: Path = DEAL_PROFILES_JSON) -> dict[str, Any]:
    validated = validate_deal_config(cfg)
    path.write_text(json.dumps(validated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return validated


def load_friends_config() -> list[dict[str, str]]:
    """Load friend Steam profiles from FRIENDS_JSON env or gitignored friends_local.json."""
    env_raw = os.environ.get("FRIENDS_JSON", "").strip()
    data: Any = None
    if env_raw:
        try:
            data = json.loads(env_raw)
        except Exception:
            data = None
    elif FRIENDS_LOCAL_JSON.exists():
        try:
            data = json.loads(FRIENDS_LOCAL_JSON.read_text(encoding="utf-8"))
        except Exception:
            data = None

    friends: list[dict[str, str]] = []
    if isinstance(data, list):
        for item in data:
            if isinstance(item, dict) and item.get("name") and item.get("steam_id"):
                sid = str(item["steam_id"]).strip()
                if sid.isdigit():
                    friends.append({"name": str(item["name"]).strip(), "steam_id": sid})
    return friends


def _ensure_cache_db(db_path: Path = DEALS_CACHE_DB) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS apps_cache (
            appid INTEGER PRIMARY KEY,
            fetched_at TEXT NOT NULL,
            payload_json TEXT NOT NULL
        );
        """
    )
    conn.commit()
    return conn


def get_cached_appdetails(conn: sqlite3.Connection, appid: int, ttl_days: int = 14) -> dict[str, Any] | None:
    row = conn.execute("SELECT fetched_at, payload_json FROM apps_cache WHERE appid = ?", (int(appid),)).fetchone()
    if not row:
        return None
    try:
        fetched = datetime.datetime.strptime(row[0], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
        if (datetime.datetime.now(datetime.timezone.utc) - fetched).days > ttl_days:
            return None
        return json.loads(row[1])
    except Exception:
        return None


def put_cached_appdetails(conn: sqlite3.Connection, appid: int, payload: dict[str, Any]) -> None:
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn.execute(
        "INSERT OR REPLACE INTO apps_cache (appid, fetched_at, payload_json) VALUES (?, ?, ?)",
        (int(appid), now_iso, json.dumps(payload, ensure_ascii=False)),
    )
    conn.commit()


def _http_json(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | list[Any] | None = None,
    timeout: int = 15,
) -> Any:
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    data_bytes: bytes | None = None
    if body is not None:
        data_bytes = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data_bytes, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def fetch_cheapshark_deals(max_price: float = 25.0, pages: int = 2) -> list[dict[str, Any]]:
    """Fetch discounted Steam deals from CheapShark (storeID=1)."""
    out: list[dict[str, Any]] = []
    for page in range(pages):
        url = "https://www.cheapshark.com/api/1.0/deals?" + urllib.parse.urlencode(
            {
                "storeID": "1",
                "onSale": "1",
                "pageSize": "60",
                "pageNumber": str(page),
                "upperPrice": str(max(1.0, max_price)),
                "sortBy": "Deal Rating",
            }
        )
        rows = _http_json(url)
        if not isinstance(rows, list) or not rows:
            break
        for r in rows:
            sid = str(r.get("steamAppID") or "").strip()
            if not sid.isdigit():
                continue
            out.append(
                {
                    "appid": int(sid),
                    "title": str(r.get("title") or "").strip(),
                    "price_usd": float(r.get("salePrice") or 0.0),
                    "regular_usd": float(r.get("normalPrice") or 0.0),
                    "discount_pct": round(float(r.get("savings") or 0.0)),
                    "is_historical_low": False,
                    "is_free_to_keep": float(r.get("salePrice") or 0.0) == 0.0 and float(r.get("normalPrice") or 0.0) > 0,
                    "source": "CheapShark",
                    "steam_rating_pct": int(r.get("steamRatingPercent") or 0) if r.get("steamRatingPercent") else None,
                    "steam_rating_count": int(r.get("steamRatingCount") or 0) if r.get("steamRatingCount") else None,
                }
            )
    return out


def fetch_itad_deals_and_giveaways(
    itad_api_key: str,
    country: str = "BD",
    min_cut: int = 25,
    max_price: float = 25.0,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Query ITAD v2 /deals/v2 (Steam BD), /giveaways/v1, and /games/info/v2 player stats."""
    if not itad_api_key:
        return [], {}
    hdr = {"ITAD-API-Key": itad_api_key}
    deals_out: list[dict[str, Any]] = []
    itad_ids: list[str] = []
    id_to_appid: dict[str, int] = {}

    body = {
        "country": country,
        "offset": 0,
        "limit": 100,
        "sort": "-cut",
        "shops": [61],
        "filter": {
            "cut": {"min": max(0, min_cut), "max": 100},
            "price": {"min": 0, "max": max_price},
        },
    }
    res = _http_json("https://api.isthereanydeal.com/deals/v2", method="POST", headers=hdr, body=body) or {}
    for row in res.get("list") or []:
        deal = row.get("deal") or {}
        price_obj = deal.get("price") or {}
        reg_obj = deal.get("regular") or {}
        flag = str(deal.get("flag") or "")
        itad_id = str(row.get("id") or "")
        # Resolve Steam AppID via /lookup/id/shop/61/v1 or URL if available
        deal_url = str(deal.get("url") or "")
        m_app = re.search(r"/app/(\d+)", deal_url)
        appid = int(m_app.group(1)) if m_app else None
        if itad_id:
            itad_ids.append(itad_id)
            if appid:
                id_to_appid[itad_id] = appid
        if appid:
            deals_out.append(
                {
                    "appid": appid,
                    "itad_id": itad_id,
                    "title": str(row.get("title") or ""),
                    "price_usd": float(price_obj.get("amount") or 0.0),
                    "regular_usd": float(reg_obj.get("amount") or 0.0),
                    "discount_pct": int(deal.get("cut") or 0),
                    "is_historical_low": flag in ("N", "H"),
                    "historical_low_flag": flag,
                    "is_free_to_keep": int(deal.get("cut") or 0) == 100,
                    "source": "ITAD",
                }
            )

    giveaways = _http_json(f"https://api.isthereanydeal.com/giveaways/v1?country={urllib.parse.quote(country)}&limit=30", headers=hdr) or {}
    for g in giveaways if isinstance(giveaways, list) else (giveaways.get("list") or []):
        g_url = str(g.get("url") or "")
        m_app = re.search(r"/app/(\d+)", g_url)
        if m_app:
            deals_out.append(
                {
                    "appid": int(m_app.group(1)),
                    "title": str(g.get("title") or ""),
                    "price_usd": 0.0,
                    "regular_usd": 0.0,
                    "discount_pct": 100,
                    "is_historical_low": True,
                    "historical_low_flag": "FREE",
                    "is_free_to_keep": True,
                    "source": "ITAD Giveaway",
                }
            )

    player_stats_by_appid: dict[int, dict[str, Any]] = {}
    for gid in itad_ids[:40]:
        appid = id_to_appid.get(gid)
        if not appid:
            continue
        info = _http_json(f"https://api.isthereanydeal.com/games/info/v2?id={urllib.parse.quote(gid)}", headers=hdr) or {}
        if isinstance(info, dict) and isinstance(info.get("players"), dict):
            player_stats_by_appid[appid] = info["players"]

    return deals_out, player_stats_by_appid  # type: ignore[return-value]


def fetch_steam_owned_appids(steam_id: str, steam_api_key: str) -> set[int]:
    """Fetch public owned Steam AppIDs for a user or friend via GetOwnedGames/v1."""
    if not steam_id or not steam_api_key:
        return set()
    url = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v1/?" + urllib.parse.urlencode(
        {
            "key": steam_api_key,
            "steamid": steam_id,
            "include_played_free_games": "1",
            "format": "json",
        }
    )
    res = _http_json(url) or {}
    games = (res.get("response") or {}).get("games") or []
    return {int(g["appid"]) for g in games if isinstance(g, dict) and g.get("appid")}


def fetch_steam_wishlist_appids(steam_id: str) -> set[int]:
    """Fetch public Steam Wishlist AppIDs."""
    if not steam_id:
        return set()
    url = "https://api.steampowered.com/IWishlistService/GetWishlist/v1/?" + urllib.parse.urlencode({"steamid": steam_id})
    res = _http_json(url) or {}
    items = (res.get("response") or {}).get("items") or []
    out = {int(it["appid"]) for it in items if isinstance(it, dict) and it.get("appid")}
    if out:
        return out
    legacy = _http_json(f"https://store.steampowered.com/wishlist/profiles/{urllib.parse.quote(steam_id)}/wishlistdata/?p=0")
    if isinstance(legacy, dict):
        return {int(k) for k in legacy.keys() if str(k).isdigit()}
    return set()


def _parse_release_age_days(release_date_str: str | None) -> int | None:
    if not release_date_str:
        return None
    s = str(release_date_str).strip()
    for fmt in ("%d %b, %Y", "%b %d, %Y", "%Y-%m-%d"):
        try:
            dt = datetime.datetime.strptime(s, fmt).replace(tzinfo=datetime.timezone.utc)
            return max(0, (datetime.datetime.now(datetime.timezone.utc) - dt).days)
        except ValueError:
            continue
    return None


def _extract_play_modes(categories: list[str]) -> list[str]:
    modes: list[str] = []
    for c in categories:
        low = str(c).strip().lower()
        if low in PLAY_MODE_LABELS:
            lbl = PLAY_MODE_LABELS[low]
            if lbl not in modes:
                modes.append(lbl)
    return modes


def enrich_deal_with_steam(
    deal: dict[str, Any],
    cache_conn: sqlite3.Connection,
    country: str = "bd",
    itad_players: dict[str, Any] | None = None,
    delay: float = 0.35,
) -> dict[str, Any]:
    """Enrich a candidate deal using cached Steam appdetails + live CCU + overall/recent reviews."""
    appid = int(deal["appid"])
    cached = get_cached_appdetails(cache_conn, appid)
    if cached is None:
        time.sleep(delay)
        raw = _http_json(f"https://store.steampowered.com/api/appdetails?appids={appid}&cc={country}&l=en") or {}
        block = raw.get(str(appid), {}) if isinstance(raw, dict) else {}
        if block.get("success") and isinstance(block.get("data"), dict):
            cached = block["data"]
            put_cached_appdetails(cache_conn, appid, cached)
        else:
            cached = {}

    title = str(cached.get("name") or deal.get("title") or f"App {appid}")
    app_type = str(cached.get("type") or "game").lower()
    genres = [str(g.get("description")) for g in (cached.get("genres") or []) if g.get("description")]
    categories = [str(c.get("description")) for c in (cached.get("categories") or []) if c.get("description")]
    play_modes = _extract_play_modes(categories)
    release_str = str((cached.get("release_date") or {}).get("date") or "")
    age_days = _parse_release_age_days(release_str)

    # Regional BD/USD price verification from appdetails if available
    price_usd = float(deal.get("price_usd") or 0.0)
    regular_usd = float(deal.get("regular_usd") or price_usd)
    discount_pct = int(deal.get("discount_pct") or 0)
    if cached.get("is_free"):
        price_usd = 0.0
    elif isinstance(cached.get("price_overview"), dict):
        po = cached["price_overview"]
        if po.get("final") is not None:
            price_usd = round(float(po["final"]) / 100.0, 2)
        if po.get("initial") is not None:
            regular_usd = round(float(po["initial"]) / 100.0, 2)
        if po.get("discount_percent") is not None:
            discount_pct = int(po["discount_percent"])

    # GPU / PC specs inference for coherent Vega 7 / upgrade GPU cross-referencing
    pc_req = cached.get("pc_requirements") or {}
    min_s = _extract_steam_specs(pc_req.get("minimum") if isinstance(pc_req, dict) else "")
    rec_s = _extract_steam_specs(pc_req.get("recommended") if isinstance(pc_req, dict) else "")
    install_gb = parse_install_gb((rec_s or min_s).get("storage"), default=15.0)
    g_min = infer_gpu_tier(min_s.get("gpu"), default=2.5) if min_s else 2.5
    g_rec = max(g_min, infer_gpu_tier(rec_s.get("gpu"), default=4.5)) if rec_s else max(g_min, 4.5)
    mapped_genre, mapped_setting = map_steam_genre_and_setting(title, genres, [])
    cpu_dem = infer_cpu_demand((rec_s or min_s).get("cpu"), mapped_genre, install_gb)

    # Live CCU
    ccu = deal.get("ccu")
    if ccu is None:
        pl = _http_json(f"https://api.steampowered.com/ISteamUserStats/GetNumberOfCurrentPlayers/v1/?appid={appid}") or {}
        resp = pl.get("response") or {}
        if resp.get("result") == 1:
            ccu = int(resp.get("player_count", 0))

    # Overall & recent Steam reviews + median reviewer playtime
    overall_pct = deal.get("overall_review_pct")
    recent_pct = deal.get("recent_review_pct")
    review_count = deal.get("review_count")
    median_playtime_h = deal.get("median_playtime_hours")
    tags: list[str] = list(deal.get("tags") or [])

    if overall_pct is None or recent_pct is None:
        rev_all = _http_json(
            f"https://store.steampowered.com/appreviews/{appid}?json=1&filter=all&language=all&purchase_type=all&num_per_page=20"
        ) or {}
        qs_all = rev_all.get("query_summary") or {}
        if qs_all.get("total_reviews"):
            review_count = int(qs_all["total_reviews"])
            overall_pct = round((int(qs_all.get("total_positive", 0)) / review_count) * 100)
        if median_playtime_h is None:
            hrs = [
                round(float((r.get("author") or {}).get("playtime_forever", 0)) / 60.0, 1)
                for r in (rev_all.get("reviews") or [])
                if (r.get("author") or {}).get("playtime_forever")
            ]
            if hrs:
                median_playtime_h = round(statistics.median(hrs), 1)

        rev_rec = _http_json(
            f"https://store.steampowered.com/appreviews/{appid}?json=1&filter=recent&language=all&purchase_type=all&num_per_page=0"
        ) or {}
        qs_rec = rev_rec.get("query_summary") or {}
        if qs_rec.get("total_reviews"):
            recent_pct = round((int(qs_rec.get("total_positive", 0)) / int(qs_rec["total_reviews"])) * 100)
        elif recent_pct is None:
            recent_pct = overall_pct

    # Supplement community tags via SteamSpy when tags are empty
    if not tags:
        spy = _http_json(f"https://steamspy.com/api.php?request=appdetails&appid={appid}") or {}
        if isinstance(spy, dict) and isinstance(spy.get("tags"), dict):
            tags = list(spy["tags"].keys())[:10]

    # Player trend / retention ratio (ITAD players.recent/peak if available, else None)
    p_info = itad_players or deal.get("players_history") or {}
    p_recent = p_info.get("recent") or p_info.get("day") or ccu
    p_peak = p_info.get("peak")
    retention_ratio = round(float(p_recent) / float(p_peak), 3) if (p_recent is not None and p_peak) else None

    return {
        "appid": appid,
        "title": title,
        "app_type": app_type,
        "steam_url": f"https://store.steampowered.com/app/{appid}/",
        "price_usd": price_usd,
        "regular_usd": regular_usd,
        "discount_pct": discount_pct,
        "is_historical_low": bool(deal.get("is_historical_low")),
        "historical_low_flag": deal.get("historical_low_flag") or ("ATL" if deal.get("is_historical_low") else ""),
        "is_free_to_keep": bool(deal.get("is_free_to_keep")) or (discount_pct == 100),
        "genres": genres,
        "mapped_genre": mapped_genre,
        "mapped_setting": mapped_setting,
        "tags": tags,
        "play_modes": play_modes,
        "release_date": release_str,
        "age_days": age_days,
        "ccu": int(ccu or 0),
        "players_peak": int(p_peak) if p_peak else None,
        "retention_ratio": retention_ratio,
        "overall_review_pct": overall_pct if overall_pct is not None else 0,
        "recent_review_pct": recent_pct if recent_pct is not None else (overall_pct or 0),
        "review_count": review_count if review_count is not None else 0,
        "median_playtime_hours": median_playtime_h,
        "installGB": install_gb,
        "gpuMinTier": g_min,
        "gpuRecTier": g_rec,
        "cpuDemand": cpu_dem,
        "specs": {
            "min": {
                "gpu": min_s.get("gpu", "Tier " + str(g_min)),
                "ram": min_s.get("ram", "8 GB"),
            },
            "rec": {
                "gpu": rec_s.get("gpu", "Tier " + str(g_rec)),
                "ram": rec_s.get("ram", "16 GB"),
            },
        },
        "source": deal.get("source", "Steam"),
    }


def _profile_matches_game(profile: dict[str, Any], game: dict[str, Any]) -> bool:
    match = profile.get("match") or {}
    max_age = match.get("max_age_days")
    if max_age is not None:
        age = game.get("age_days")
        if age is None or int(age) > int(max_age):
            return False

    game_tags = {str(t).lower() for t in (game.get("tags") or [])}
    game_genres = {str(g).lower() for g in (game.get("genres") or [])}
    game_modes = {str(m).lower() for m in (game.get("play_modes") or [])}

    want_tags = {str(t).lower() for t in (match.get("any_tags") or [])}
    want_genres = {str(g).lower() for g in (match.get("any_genres") or [])}
    want_modes = {str(m).lower() for m in (match.get("any_modes") or [])}

    if not want_tags and not want_genres and not want_modes:
        return True
    return bool((want_tags & game_tags) or (want_genres & game_genres) or (want_modes & game_modes))


def evaluate_deal_against_config(
    game: dict[str, Any],
    cfg: dict[str, Any],
    is_wishlisted: bool = False,
) -> tuple[bool, list[str], list[str]]:
    """Evaluate one enriched deal against global gates and declarative profiles.

    Returns (passed, matched_profile_ids, rejection_reasons).
    """
    glob = cfg.get("globals") or {}
    reasons: list[str] = []

    if str(game.get("app_type", "game")).lower() in {str(x).lower() for x in (glob.get("exclude_types") or [])}:
        return False, [], ["excluded_app_type"]

    blocked = {str(t).lower() for t in (glob.get("blocked_tags") or [])}
    game_tags = {str(t).lower() for t in (game.get("tags") or [])}
    if blocked & game_tags:
        return False, [], ["blocked_tag"]

    price_usd = float(game.get("price_usd") or 0.0)
    discount_pct = int(game.get("discount_pct") or 0)
    is_atl = bool(game.get("is_historical_low"))
    is_free = bool(game.get("is_free_to_keep"))

    if is_free and glob.get("include_free_to_keep", True):
        return True, ["free_to_keep"], []

    max_price = float(glob.get("max_price_usd", 20.0))
    if price_usd > max_price:
        return False, [], [f"price ${price_usd:.2f} > ${max_price:.2f}"]

    min_disc = int(glob.get("min_discount_pct", 50))
    passes_discount = discount_pct >= min_disc or (bool(glob.get("include_historical_lows", True)) and is_atl)
    if not passes_discount:
        return False, [], [f"discount {discount_pct}% < {min_disc}% and not ATL"]

    if is_wishlisted and glob.get("wishlist_bypass_discovery_filters", True):
        return True, ["wishlist"], []

    matched_profiles: list[str] = []
    for prof in cfg.get("profiles") or []:
        if not prof.get("enabled", True):
            continue
        if not _profile_matches_game(prof, game):
            continue
        rules = prof.get("rules") or {}
        pid = str(prof["id"])
        fail_reasons: list[str] = []

        if not rules.get("ignore_ccu_decay", False):
            min_ccu = int(rules.get("min_ccu", 0))
            if int(game.get("ccu") or 0) < min_ccu:
                fail_reasons.append(f"{pid}:ccu<{min_ccu}")
            min_ret = float(rules.get("min_retention_ratio", 0.0))
            if min_ret > 0 and game.get("retention_ratio") is not None:
                if float(game["retention_ratio"]) < min_ret:
                    fail_reasons.append(f"{pid}:retention<{min_ret}")

        if int(game.get("overall_review_pct") or 0) < int(rules.get("min_overall_review_pct", 0)):
            fail_reasons.append(f"{pid}:overall_rev")
        if int(game.get("recent_review_pct") or 0) < int(rules.get("min_recent_review_pct", 0)):
            fail_reasons.append(f"{pid}:recent_rev")
        if int(game.get("review_count") or 0) < int(rules.get("min_review_count", 0)):
            fail_reasons.append(f"{pid}:rev_count")

        min_pt = float(rules.get("min_median_playtime_hours", 0))
        if min_pt > 0 and game.get("median_playtime_hours") is not None:
            if float(game["median_playtime_hours"]) < min_pt:
                fail_reasons.append(f"{pid}:playtime")

        if not fail_reasons:
            matched_profiles.append(pid)
        else:
            reasons.extend(fail_reasons)

    if matched_profiles:
        return True, matched_profiles, []
    return False, [], reasons or ["no_matching_profile"]


def tag_ownership_and_awards(
    deals: list[dict[str, Any]],
    my_owned_appids: set[int],
    friends_owned: dict[str, set[int]],
    awards_by_appid: dict[int, list[str]],
    catalog_by_appid: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Attach owned_by, friend_owned_solo, award_badges, and catalog_game_id without dropping deals."""
    for d in deals:
        appid = int(d["appid"])
        owners: list[str] = []
        if appid in my_owned_appids:
            owners.append("You")
        friend_owners: list[str] = []
        for fname, fapps in friends_owned.items():
            if appid in fapps:
                owners.append(fname)
                friend_owners.append(fname)

        modes = {str(m).lower() for m in (d.get("play_modes") or [])}
        has_coop_or_pvp = any(k in m for m in modes for k in ("co-op", "pvp", "mmo"))
        d["owned_by"] = owners
        d["friend_owned_solo"] = bool(friend_owners) and ("You" not in owners) and not has_coop_or_pvp
        d["award_badges"] = awards_by_appid.get(appid, [])
        cat = catalog_by_appid.get(appid)
        d["catalog_game_id"] = cat.get("id") if cat else None
        d["catalog_ownership"] = cat.get("ownership") if cat else None
    return deals


def filter_unseen_deals(
    deals: list[dict[str, Any]],
    seen_path: Path = SEEN_DEALS_JSON,
    cooldown_days: int = 14,
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Return deals not alerted within cooldown_days and updated seen map."""
    now = datetime.datetime.now(datetime.timezone.utc)
    seen: dict[str, str] = {}
    if seen_path.exists():
        try:
            raw = json.loads(seen_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                seen = raw
        except Exception:
            seen = {}

    fresh_seen: dict[str, str] = {}
    for k, ts in seen.items():
        try:
            dt = datetime.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=datetime.timezone.utc)
            if (now - dt).days <= cooldown_days:
                fresh_seen[k] = ts
        except Exception:
            continue

    unseen: list[dict[str, Any]] = []
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    for d in deals:
        key = f"{d['appid']}:{d.get('discount_pct', 0)}"
        if key not in fresh_seen:
            unseen.append(d)
            fresh_seen[key] = now_iso
    return unseen, fresh_seen


def build_public_snapshot(deals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Strip personal/friend Steam ownership fields before writing any git-tracked snapshot."""
    sanitized: list[dict[str, Any]] = []
    for d in deals:
        copy = {
            k: v
            for k, v in d.items()
            if k not in ("owned_by", "friend_owned_solo", "is_wishlisted", "catalog_ownership")
        }
        sanitized.append(copy)
    return sanitized


def format_telegram_digest(deals: list[dict[str, Any]], max_chars: int = 4000) -> list[str]:
    """Format matched deals into <= 4096-char Telegram HTML messages."""
    if not deals:
        return []

    lines: list[str] = [f"<b>Steam Deal Radar (BD/USD)</b> — {len(deals)} match(es)\n"]
    for d in deals[:40]:
        title = html.escape(str(d.get("title", "")))
        url = html.escape(str(d.get("steam_url", "")))
        price_str = "FREE" if float(d.get("price_usd") or 0) == 0 else f"${float(d['price_usd']):.2f}"
        atl = " [ATL]" if d.get("is_historical_low") else ""
        profs = ", ".join(d.get("matched_profiles") or [])
        owners = ", ".join(d.get("owned_by") or [])
        own_txt = f" | Owned: {html.escape(owners)}" if owners else ""
        awards = " | " + html.escape(d["award_badges"][0]) if d.get("award_badges") else ""
        rev = f"{d.get('overall_review_pct', 0)}% ({d.get('review_count', 0)})"
        ccu = f"{int(d.get('ccu') or 0):,} CCU"
        entry = (
            f"• <a href=\"{url}\"><b>{title}</b></a> — <b>{price_str}</b> (-{d.get('discount_pct', 0)}%){atl}\n"
            f"  <i>{html.escape(profs)}</i> | {rev} | {ccu}{own_txt}{awards}\n"
        )
        lines.append(entry)

    chunks: list[str] = []
    cur = ""
    for ln in lines:
        if len(cur) + len(ln) > max_chars and cur:
            chunks.append(cur)
            cur = ln
        else:
            cur += ln
    if cur:
        chunks.append(cur)
    return chunks


def send_telegram_digest(
    deals: list[dict[str, Any]],
    bot_token: str | None = None,
    chat_id: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Send digest via Telegram Bot API; safe no-op if credentials are unset."""
    token = (bot_token or os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    cid = (chat_id or os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
    messages = format_telegram_digest(deals)
    if not messages:
        return {"sent": 0, "reason": "no_unseen_deals"}
    if dry_run or not token or not cid:
        return {"sent": 0, "preview_count": len(messages), "reason": "dry_run_or_missing_telegram_creds"}

    sent = 0
    for msg in messages:
        payload = json.dumps(
            {
                "chat_id": cid,
                "text": msg,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=payload,
            headers={"Content-Type": "application/json", "User-Agent": USER_AGENT},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            if 200 <= resp.status < 300:
                sent += 1
    return {"sent": sent, "messages": len(messages)}


def _offline_fixtures() -> tuple[list[dict[str, Any]], dict[int, dict[str, Any]]]:
    candidates = [
        {"appid": 578080, "title": "PUBG: BATTLEGROUNDS", "price_usd": 0.0, "regular_usd": 0.0, "discount_pct": 100, "is_free_to_keep": False, "is_historical_low": False, "source": "Offline"},
        {"appid": 990001, "title": "Dead Battle Royale", "price_usd": 4.99, "regular_usd": 29.99, "discount_pct": 83, "is_historical_low": True, "source": "Offline"},
        {"appid": 990002, "title": "Scam With Your Friends", "price_usd": 3.49, "regular_usd": 9.99, "discount_pct": 65, "is_historical_low": True, "source": "Offline"},
        {"appid": 292030, "title": "The Witcher 3: Wild Hunt", "price_usd": 5.99, "regular_usd": 29.99, "discount_pct": 80, "is_historical_low": False, "source": "Offline"},
        {"appid": 990003, "title": "Review Bombed Co-op", "price_usd": 4.99, "regular_usd": 19.99, "discount_pct": 75, "is_historical_low": False, "source": "Offline"},
    ]
    enriched = {
        990001: {
            "appid": 990001, "title": "Dead Battle Royale", "app_type": "game", "steam_url": "https://store.steampowered.com/app/990001/",
            "price_usd": 4.99, "regular_usd": 29.99, "discount_pct": 83, "is_historical_low": True, "historical_low_flag": "ATL", "is_free_to_keep": False,
            "genres": ["Action"], "mapped_genre": "fps-shooter", "mapped_setting": "realistic-modern",
            "tags": ["Battle Royale", "FPS"], "play_modes": ["PvP", "Online PvP"], "release_date": "10 Jan, 2022", "age_days": 1400,
            "ccu": 40, "players_peak": 25000, "retention_ratio": 0.002, "overall_review_pct": 74, "recent_review_pct": 68, "review_count": 4000,
            "median_playtime_hours": 14.0, "installGB": 45.0, "gpuMinTier": 4.2, "gpuRecTier": 6.5, "cpuDemand": "high",
            "specs": {"min": {"gpu": "GTX 1060", "ram": "8 GB"}, "rec": {"gpu": "RTX 2060", "ram": "16 GB"}}, "source": "Offline",
        },
        990002: {
            "appid": 990002, "title": "Scam With Your Friends", "app_type": "game", "steam_url": "https://store.steampowered.com/app/990002/",
            "price_usd": 3.49, "regular_usd": 9.99, "discount_pct": 65, "is_historical_low": True, "historical_low_flag": "ATL", "is_free_to_keep": False,
            "genres": ["Indie", "Casual"], "mapped_genre": "puzzle-platformer", "mapped_setting": "realistic-modern",
            "tags": ["Online Co-Op", "Party Game", "Comedy", "Indie"], "play_modes": ["Online Co-op", "Co-op"], "release_date": "10 Nov, 2026", "age_days": 34,
            "ccu": 85, "players_peak": 140, "retention_ratio": 0.607, "overall_review_pct": 91, "recent_review_pct": 92, "review_count": 65,
            "median_playtime_hours": 6.5, "installGB": 3.0, "gpuMinTier": 1.5, "gpuRecTier": 3.0, "cpuDemand": "low",
            "specs": {"min": {"gpu": "Vega 7", "ram": "4 GB"}, "rec": {"gpu": "GTX 1050", "ram": "8 GB"}}, "source": "Offline",
        },
        292030: {
            "appid": 292030, "title": "The Witcher 3: Wild Hunt", "app_type": "game", "steam_url": "https://store.steampowered.com/app/292030/",
            "price_usd": 5.99, "regular_usd": 29.99, "discount_pct": 80, "is_historical_low": False, "historical_low_flag": "", "is_free_to_keep": False,
            "genres": ["RPG"], "mapped_genre": "rpg", "mapped_setting": "fantasy",
            "tags": ["Open World", "RPG", "Story Rich"], "play_modes": ["Single-player"], "release_date": "18 May, 2015", "age_days": 4200,
            "ccu": 150, "players_peak": 103000, "retention_ratio": 0.001, "overall_review_pct": 96, "recent_review_pct": 94, "review_count": 720000,
            "median_playtime_hours": 42.0, "installGB": 50.0, "gpuMinTier": 3.5, "gpuRecTier": 5.5, "cpuDemand": "medium",
            "specs": {"min": {"gpu": "GTX 660", "ram": "6 GB"}, "rec": {"gpu": "GTX 1070", "ram": "8 GB"}}, "source": "Offline",
        },
        990003: {
            "appid": 990003, "title": "Review Bombed Co-op", "app_type": "game", "steam_url": "https://store.steampowered.com/app/990003/",
            "price_usd": 4.99, "regular_usd": 19.99, "discount_pct": 75, "is_historical_low": False, "historical_low_flag": "", "is_free_to_keep": False,
            "genres": ["Action"], "mapped_genre": "fps-shooter", "mapped_setting": "futuristic",
            "tags": ["Online Co-Op", "Co-op"], "play_modes": ["Online Co-op"], "release_date": "01 Feb, 2024", "age_days": 1000,
            "ccu": 900, "players_peak": 5000, "retention_ratio": 0.18, "overall_review_pct": 88, "recent_review_pct": 32, "review_count": 12000,
            "median_playtime_hours": 12.0, "installGB": 35.0, "gpuMinTier": 4.0, "gpuRecTier": 6.0, "cpuDemand": "medium",
            "specs": {"min": {"gpu": "GTX 1060", "ram": "8 GB"}, "rec": {"gpu": "RTX 2060", "ram": "16 GB"}}, "source": "Offline",
        },
    }
    return candidates, enriched


def run_deal_radar(
    offline: bool = False,
    limit: int = 35,
    notify_telegram: bool = False,
    write_public_snapshot: bool = False,
    progress_cb: Callable[[int, int, str], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Execute full collect -> enrich -> profile match -> friend tag -> persist/notify pipeline."""
    cfg = load_deal_config()
    glob = cfg["globals"]
    country = str(glob.get("country") or "BD")
    steam_key = os.environ.get("STEAM_API_KEY", "").strip()
    itad_key = os.environ.get("ITAD_API_KEY", "").strip()
    my_steam_id = os.environ.get("MY_STEAM_ID64", "").strip()

    if offline:
        raw_cands, offline_map = _offline_fixtures()
        itad_players: dict[int, dict[str, Any]] = {}
        my_owned: set[int] = set()
        my_wishlist: set[int] = set()
        friends_owned: dict[str, set[int]] = {"Alex": {292030, 990002}}
    else:
        offline_map = {}
        cs_deals = fetch_cheapshark_deals(max_price=float(glob.get("max_price_usd", 20.0)) * 1.25)
        itad_deals, itad_players = fetch_itad_deals_and_giveaways(
            itad_key,
            country=country,
            min_cut=max(10, int(glob.get("min_discount_pct", 50)) - 20),
            max_price=float(glob.get("max_price_usd", 20.0)) * 1.25,
        )
        merged: dict[int, dict[str, Any]] = {}
        for d in cs_deals + itad_deals:
            aid = int(d["appid"])
            if aid not in merged:
                merged[aid] = d
            else:
                if d.get("is_historical_low"):
                    merged[aid]["is_historical_low"] = True
                    merged[aid]["historical_low_flag"] = d.get("historical_low_flag") or "ATL"
                if d.get("source") == "ITAD":
                    merged[aid]["price_usd"] = d["price_usd"]
                    merged[aid]["discount_pct"] = d["discount_pct"]
        raw_cands = list(merged.values())[:limit]
        my_owned = fetch_steam_owned_appids(my_steam_id, steam_key)
        my_wishlist = fetch_steam_wishlist_appids(my_steam_id)
        friends_owned = {
            f["name"]: fetch_steam_owned_appids(f["steam_id"], steam_key)
            for f in load_friends_config()
        }

    # Build award & catalog cross-reference maps
    awards_by_appid: dict[int, list[str]] = {}
    if AWARDS_JSON.exists():
        for a in json.loads(AWARDS_JSON.read_text(encoding="utf-8")):
            if a.get("steam_app_id"):
                aid = int(a["steam_app_id"])
                lbl = f"{a['event']} {a['year']} {'GOTY' if a.get('goty_status') == 'goty_winner' else ('Winner' if a.get('result') == 'winner' else 'Nominee')}"
                awards_by_appid.setdefault(aid, []).append(lbl)

    catalog_by_appid: dict[int, dict[str, Any]] = {}
    if GAMES_JSON.exists():
        for g in json.loads(GAMES_JSON.read_text(encoding="utf-8")):
            aid = _extract_steam_appid(g)
            if aid:
                catalog_by_appid[aid] = g

    conn = _ensure_cache_db()
    matched_deals: list[dict[str, Any]] = []
    rejected_count = 0
    total = len(raw_cands)
    try:
        for idx, cand in enumerate(raw_cands, start=1):
            if cancel_check and cancel_check():
                break
            aid = int(cand["appid"])
            if progress_cb:
                progress_cb(idx, total, f"Checking deal: {cand.get('title') or aid}")

            if offline and aid in offline_map:
                enriched = dict(offline_map[aid])
            elif offline:
                continue
            else:
                enriched = enrich_deal_with_steam(
                    cand,
                    conn,
                    country=country.lower(),
                    itad_players=itad_players.get(aid),
                )

            is_wl = aid in my_wishlist
            passed, matched_profs, _reasons = evaluate_deal_against_config(enriched, cfg, is_wishlisted=is_wl)
            if passed:
                enriched["matched_profiles"] = matched_profs
                enriched["is_wishlisted"] = is_wl
                matched_deals.append(enriched)
            else:
                rejected_count += 1
    finally:
        conn.close()

    tag_ownership_and_awards(matched_deals, my_owned, friends_owned, awards_by_appid, catalog_by_appid)
    matched_deals.sort(
        key=lambda d: (
            0 if d.get("is_free_to_keep") else (1 if d.get("is_wishlisted") else 2),
            0 if d.get("is_historical_low") else 1,
            -int(d.get("discount_pct") or 0),
            -int(d.get("overall_review_pct") or 0),
        )
    )

    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    payload = {
        "updated_at": now_iso,
        "country": country,
        "currency": str(glob.get("currency") or "USD"),
        "scanned": len(raw_cands),
        "matched_count": len(matched_deals),
        "rejected_count": rejected_count,
        "deals": matched_deals,
    }

    if not offline:
        DEALS_LIVE_CACHE.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    unseen, updated_seen = filter_unseen_deals(
        matched_deals,
        cooldown_days=int(glob.get("dedup_cooldown_days", 14)),
    )
    tg_result: dict[str, Any] = {"sent": 0, "reason": "skipped"}
    if notify_telegram:
        tg_result = send_telegram_digest(unseen, dry_run=offline)
        if not offline:
            SEEN_DEALS_JSON.write_text(json.dumps(updated_seen, indent=2) + "\n", encoding="utf-8")

    if write_public_snapshot and not offline:
        pub_payload = {
            "updated_at": now_iso,
            "country": country,
            "currency": str(glob.get("currency") or "USD"),
            "matched_count": len(matched_deals),
            "deals": build_public_snapshot(matched_deals),
        }
        DEALS_PUBLIC_SNAPSHOT.write_text(json.dumps(pub_payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return {**payload, "unseen_count": len(unseen), "telegram": tg_result}


_DEALS_LOCK = threading.Lock()
_DEALS_CANCEL = threading.Event()
_DEALS_STATE: dict[str, Any] = {
    "running": False,
    "done": 0,
    "total": 0,
    "message": "Idle",
    "matched_count": 0,
    "error": "",
}


def get_deals_refresh_status() -> dict[str, Any]:
    with _DEALS_LOCK:
        return dict(_DEALS_STATE)


def cancel_background_deals_refresh() -> dict[str, Any]:
    _DEALS_CANCEL.set()
    with _DEALS_LOCK:
        _DEALS_STATE["message"] = "Cancelling deals refresh..."
        return dict(_DEALS_STATE)


def start_background_deals_refresh(limit: int = 35, notify_telegram: bool = False) -> dict[str, Any]:
    with _DEALS_LOCK:
        if _DEALS_STATE["running"]:
            raise RuntimeError("Deals refresh is already running.")
        _DEALS_CANCEL.clear()
        _DEALS_STATE.update(
            {
                "running": True,
                "done": 0,
                "total": 0,
                "message": "Fetching BD/USD Steam deals...",
                "matched_count": 0,
                "error": "",
            }
        )

    def _progress(done: int, total: int, msg: str) -> None:
        with _DEALS_LOCK:
            _DEALS_STATE["done"] = done
            _DEALS_STATE["total"] = total
            _DEALS_STATE["message"] = msg

    def _worker() -> None:
        try:
            res = run_deal_radar(
                offline=False,
                limit=limit,
                notify_telegram=notify_telegram,
                progress_cb=_progress,
                cancel_check=_DEALS_CANCEL.is_set,
            )
            with _DEALS_LOCK:
                _DEALS_STATE["matched_count"] = res.get("matched_count", 0)
                _DEALS_STATE["message"] = (
                    f"Scanned {res.get('scanned', 0)} deals -> {res.get('matched_count', 0)} matched active rules."
                )
        except Exception as exc:
            with _DEALS_LOCK:
                _DEALS_STATE["error"] = str(exc)
                _DEALS_STATE["message"] = f"Deals refresh error: {exc}"
        finally:
            with _DEALS_LOCK:
                _DEALS_STATE["running"] = False

    threading.Thread(target=_worker, daemon=True).start()
    return get_deals_refresh_status()


def main() -> None:
    parser = argparse.ArgumentParser(description="Steam Deal Radar (BD/USD) with profile health & friend tagging")
    parser.add_argument("--dry-run", action="store_true", help="Preview matched deals without sending Telegram")
    parser.add_argument("--offline", action="store_true", help="Use deterministic offline fixtures")
    parser.add_argument("--limit", type=int, default=35, help="Max candidate deals to enrich per run")
    parser.add_argument("--notify-telegram", action="store_true", help="Send unseen digest via Telegram Bot API")
    parser.add_argument("--public-snapshot", action="store_true", help="Write sanitized data/games/deals_public_snapshot.json")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args()

    res = run_deal_radar(
        offline=args.offline,
        limit=args.limit,
        notify_telegram=args.notify_telegram and not args.dry_run,
        write_public_snapshot=args.public_snapshot,
    )
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(
            f"Steam Deal Radar ({res['country']}/{res['currency']}): "
            f"scanned={res['scanned']} matched={res['matched_count']} rejected={res['rejected_count']}"
        )
        for d in res["deals"][:15]:
            print(
                f"  - {d['title']} | ${d['price_usd']:.2f} (-{d['discount_pct']}%) | "
                f"profiles={d.get('matched_profiles')} | rev={d.get('overall_review_pct')}%/{d.get('recent_review_pct')}% | "
                f"ccu={d.get('ccu')} | owned_by={d.get('owned_by')}"
            )


if __name__ == "__main__":
    main()
