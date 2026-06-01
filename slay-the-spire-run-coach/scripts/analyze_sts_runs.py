#!/usr/bin/env python3
"""
Analyze Slay the Spire / Slay the Spire 2 run-history files and emit
coaching-oriented statistics.

This script is intentionally dependency-free. It reads JSON run files only and
never writes to game directories.
"""
from __future__ import annotations

import argparse
import collections
import datetime as _dt
import hashlib
import json
import math
import os
from pathlib import Path
import statistics
import sys
from typing import Any, Dict, Iterable, List, Optional, Tuple

APPIDS = {
    "646570": "Slay the Spire",
    "2868840": "Slay the Spire 2",
}

ID_PREFIXES = (
    "CHARACTER.", "CARD.", "RELIC.", "POTION.", "ENCOUNTER.",
    "MONSTER.", "ACT.", "REST.", "EVENT.", "BOSS.",
)

PATH_TYPE_MAP = {
    "M": "monster",
    "?": "unknown",
    "$": "shop",
    "E": "elite",
    "R": "rest_site",
    "T": "treasure",
    "B": "boss",
    "A": "ancient",
}


def clean_id(value: Any) -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str):
        value = str(value)
    for prefix in ID_PREFIXES:
        if value.startswith(prefix):
            value = value[len(prefix):]
            break
    if value.endswith(".title"):
        value = value[:-6]
    return value


def item_id(x: Any) -> Optional[str]:
    if x is None:
        return None
    if isinstance(x, str):
        return clean_id(x)
    if not isinstance(x, dict):
        return clean_id(str(x))
    for key in ("id", "TextKey", "choice_id", "key", "picked"):
        if x.get(key):
            return clean_id(x.get(key))
    for key in ("card", "relic", "potion", "original_card", "final_card"):
        y = x.get(key)
        if isinstance(y, dict) and y.get("id"):
            return clean_id(y.get("id"))
        if isinstance(y, str):
            return clean_id(y)
    title = x.get("title")
    if isinstance(title, dict):
        return clean_id(title.get("key"))
    if isinstance(title, str):
        return clean_id(title)
    return None


def was_picked(x: Any) -> bool:
    return isinstance(x, dict) and (x.get("was_chosen") is True or x.get("was_picked") is True)


def safe_mean(values: Iterable[float]) -> float:
    vals = [v for v in values if v is not None and not math.isnan(float(v))]
    return statistics.mean(vals) if vals else 0.0


def safe_median(values: Iterable[float]) -> float:
    vals = [v for v in values if v is not None and not math.isnan(float(v))]
    return statistics.median(vals) if vals else 0.0


def pct(n: float, d: float) -> float:
    return 100.0 * n / d if d else 0.0


def dt_from_ts(ts: Any) -> Optional[str]:
    try:
        ts_i = int(ts)
    except Exception:
        return None
    if ts_i <= 0:
        return None
    try:
        return _dt.datetime.fromtimestamp(ts_i).strftime("%Y-%m-%d")
    except Exception:
        return None


def infer_date(raw: Dict[str, Any], path: Path) -> str:
    for key in ("start_time", "timestamp", "local_time", "playtime"):
        date = dt_from_ts(raw.get(key))
        if date:
            return date
    # Many STS2 files are named with a Unix start timestamp: 1780244619.run
    try:
        stem_int = int(path.stem)
    except Exception:
        stem_int = None
    date = dt_from_ts(stem_int)
    if date:
        return date
    try:
        return _dt.datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d")
    except Exception:
        return "unknown"


def iter_candidate_files(root: Path) -> Iterable[Path]:
    if root.is_file():
        yield root
        return
    if not root.exists():
        return
    suffixes = {".run", ".json"}
    # In STS1 runs folders files may not always have a helpful extension, so try
    # small extensionless files too. Keep a modest cap to avoid chewing on assets.
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.name.startswith("."):
            continue
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if size <= 0 or size > 5_000_000:
            continue
        if path.suffix.lower() in suffixes or not path.suffix:
            yield path


def load_json_file(path: Path) -> Optional[Dict[str, Any]]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None
    text = text.strip()
    if not text or not (text.startswith("{") or text.startswith("[")):
        return None
    try:
        data = json.loads(text)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def discover_paths() -> List[Path]:
    """Return likely run-history roots, not individual files."""
    roots: List[Path] = []
    home = Path.home()

    env_path = os.environ.get("STS_RUN_HISTORY_PATH")
    if env_path:
        roots.append(Path(env_path).expanduser())

    steam_userdata_candidates = [
        home / "Library/Application Support/Steam/userdata",  # macOS
        home / ".steam/steam/userdata",                       # Linux
        home / ".local/share/Steam/userdata",                 # Linux
        home / ".var/app/com.valvesoftware.Steam/.local/share/Steam/userdata",  # Flatpak
    ]

    for env_name in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        env = os.environ.get(env_name)
        if env:
            if env_name == "LOCALAPPDATA":
                steam_userdata_candidates.append(Path(env) / "Steam/userdata")
            else:
                steam_userdata_candidates.append(Path(env) / "Steam/userdata")

    # Explicit Windows defaults, harmless on Unix.
    steam_userdata_candidates.extend([
        Path("C:/Program Files (x86)/Steam/userdata"),
        Path("C:/Program Files/Steam/userdata"),
    ])

    for steam_root in steam_userdata_candidates:
        if not steam_root.exists():
            continue
        for appid in APPIDS:
            for remote in steam_root.glob(f"*/{appid}/remote"):
                if not remote.exists():
                    continue
                # STS2 currently uses profile*/saves/history/*.run.
                roots.extend(remote.glob("profile*/saves/history"))
                roots.extend(remote.glob("**/history"))
                # STS1 commonly uses runs folders.
                roots.extend(remote.glob("runs"))
                roots.extend(remote.glob("**/runs"))
                # Fallback: remote itself may contain run files.
                roots.append(remote)

    local_candidates = [
        home / "Library/Application Support/SlayTheSpire/runs",
        home / "Library/Application Support/Mega Crit/SlayTheSpire/runs",
        home / ".config/SlayTheSpire/runs",
        home / ".local/share/SlayTheSpire/runs",
        home / "AppData/Local/MegaCrit/SlayTheSpire/runs",
        home / "AppData/LocalLow/Mega Crit/SlayTheSpire/runs",
    ]
    for env_name in ("APPDATA", "LOCALAPPDATA", "USERPROFILE"):
        env = os.environ.get(env_name)
        if env:
            e = Path(env)
            local_candidates.extend([
                e / "Mega Crit/SlayTheSpire/runs",
                e / "MegaCrit/SlayTheSpire/runs",
                e / "SlayTheSpire/runs",
            ])
    roots.extend(local_candidates)

    seen = set()
    out: List[Path] = []
    for root in roots:
        root = root.expanduser()
        key = str(root)
        if key in seen or not root.exists():
            continue
        seen.add(key)
        # Keep roots that actually contain parseable-looking candidates.
        try:
            has_candidate = any(True for _, _ in zip(range(1), iter_candidate_files(root)))
        except Exception:
            has_candidate = False
        if has_candidate:
            out.append(root)
    return out


def classify_game(path: Path, raw: Dict[str, Any]) -> str:
    p = str(path)
    if "2868840" in p or "map_point_history" in raw:
        return "Slay the Spire 2"
    if "646570" in p:
        return "Slay the Spire"
    return "Slay the Spire"


def parse_sts2(raw: Dict[str, Any], path: Path) -> Dict[str, Any]:
    map_history = raw.get("map_point_history") or []
    floors = sum(len(act or []) for act in map_history)
    act_count = len(map_history)
    map_counts = collections.Counter()
    act_counts = []

    card_rewards = card_picks = card_adds = 0
    potion_uses = potions_discarded = potion_choices = potion_picks = 0
    gold_spent = hp_healed = damage_taken = removals = 0
    rest_choices = collections.Counter()
    picked_cards = collections.Counter()
    card_removed = collections.Counter()
    upgrades = collections.Counter()
    relic_choices = collections.Counter()
    ancient_choices = collections.Counter()

    floor_no = 0
    for act in map_history:
        act_counter = collections.Counter()
        for mp in act or []:
            floor_no += 1
            mpt = mp.get("map_point_type") or "unknown"
            map_counts[mpt] += 1
            act_counter[mpt] += 1
            for ps in mp.get("player_stats") or []:
                gold_spent += ps.get("gold_spent") or 0
                hp_healed += ps.get("hp_healed") or 0
                damage_taken += ps.get("damage_taken") or 0
                potion_uses += len(ps.get("potion_used") or [])
                potions_discarded += len(ps.get("potion_discarded") or [])
                if ps.get("potion_choices"):
                    potion_choices += 1
                    potion_picks += int(any(was_picked(x) for x in ps.get("potion_choices") or []))
                for c in ps.get("cards_gained") or []:
                    card_adds += 1
                for c in ps.get("cards_removed") or []:
                    removals += 1
                    cid = item_id(c)
                    if cid:
                        card_removed[cid] += 1
                for c in ps.get("upgraded_cards") or []:
                    cid = item_id(c)
                    if cid:
                        upgrades[cid] += 1
                for r in ps.get("rest_site_choices") or []:
                    rid = item_id(r)
                    if rid:
                        rest_choices[rid] += 1
                for r in ps.get("relic_choices") or []:
                    if was_picked(r):
                        rid = item_id(r)
                        if rid:
                            relic_choices[rid] += 1
                for r in ps.get("ancient_choice") or []:
                    if was_picked(r):
                        rid = item_id(r)
                        if rid:
                            ancient_choices[rid] += 1
                choices = ps.get("card_choices") or []
                if choices:
                    card_rewards += 1
                    if any(was_picked(c) for c in choices):
                        card_picks += 1
                    for c in choices:
                        if was_picked(c):
                            cid = item_id(c)
                            if cid:
                                picked_cards[cid] += 1
        act_counts.append(act_counter)

    players = raw.get("players") or []
    chars: List[str] = []
    deck_sizes: List[int] = []
    strike_defend_left = starter_left = upgraded_final = final_potions = final_potion_slots = 0
    final_cards = collections.Counter()
    for pl in players:
        ch = clean_id(pl.get("character"))
        if ch:
            chars.append(ch)
        deck = pl.get("deck") or []
        deck_sizes.append(len(deck))
        final_potions += len(pl.get("potions") or [])
        final_potion_slots += pl.get("max_potion_slot_count") or 0
        for c in deck:
            cid = clean_id(c.get("id")) or ""
            final_cards[cid] += 1
            if c.get("floor_added_to_deck") == 1:
                starter_left += 1
            if cid.startswith("STRIKE") or cid.startswith("DEFEND"):
                strike_defend_left += 1
            if (c.get("current_upgrade_level") or 0) > 0:
                upgraded_final += 1

    killed = clean_id(raw.get("killed_by_encounter")) or clean_id(raw.get("killed_by_event"))
    return {
        "path": str(path),
        "game": classify_game(path, raw),
        "date": infer_date(raw, path),
        "win": bool(raw.get("win")),
        "abandoned": bool(raw.get("was_abandoned")),
        "ascension": raw.get("ascension"),
        "floors": floors,
        "acts": act_count,
        "characters": tuple(chars) or ("unknown",),
        "killed_by": killed,
        "runtime_min": round((raw.get("run_time") or 0) / 60.0, 1),
        "map_counts": dict(map_counts),
        "elites_total": map_counts.get("elite", 0),
        "elites_act1": act_counts[0].get("elite", 0) if act_counts else 0,
        "shops": map_counts.get("shop", 0),
        "rests": map_counts.get("rest_site", 0),
        "unknowns": map_counts.get("unknown", 0),
        "card_rewards": card_rewards,
        "card_picks": card_picks,
        "card_adds": card_adds,
        "potion_uses": potion_uses,
        "potions_discarded": potions_discarded,
        "potion_choices": potion_choices,
        "potion_picks": potion_picks,
        "gold_spent": gold_spent,
        "hp_healed": hp_healed,
        "damage_taken": damage_taken,
        "deck_sizes": deck_sizes,
        "player_count": max(1, len(players)),
        "strike_defend_left": strike_defend_left,
        "starter_left": starter_left,
        "upgraded_final": upgraded_final,
        "final_potions": final_potions,
        "final_potion_slots": final_potion_slots,
        "removals": removals,
        "rest_choices": dict(rest_choices),
        "picked_cards": dict(picked_cards),
        "card_removed": dict(card_removed),
        "upgrades": dict(upgrades),
        "relic_choices": dict(relic_choices),
        "ancient_choices": dict(ancient_choices),
        "final_cards": dict(final_cards),
    }


def parse_sts1(raw: Dict[str, Any], path: Path) -> Dict[str, Any]:
    floors = raw.get("floor_reached") or raw.get("floor") or 0
    try:
        floors = int(floors)
    except Exception:
        floors = 0
    path_per_floor = raw.get("path_per_floor") or raw.get("path_taken") or []
    if not floors and isinstance(path_per_floor, list):
        floors = len(path_per_floor)
    map_counts = collections.Counter()
    if isinstance(path_per_floor, list):
        for symbol in path_per_floor:
            s = str(symbol)
            map_counts[PATH_TYPE_MAP.get(s, s.lower())] += 1

    card_rewards = card_picks = 0
    picked_cards = collections.Counter()
    for choice in raw.get("card_choices") or []:
        if not isinstance(choice, dict):
            continue
        card_rewards += 1
        picked = choice.get("picked")
        if picked and str(picked).upper() not in {"SKIP", "NONE"}:
            card_picks += 1
            picked_cards[clean_id(picked) or str(picked)] += 1

    campfire = collections.Counter()
    for c in raw.get("campfire_choices") or []:
        if isinstance(c, dict):
            key = clean_id(c.get("key") or c.get("data") or c.get("choice"))
            if key:
                campfire[key] += 1

    master_deck = raw.get("master_deck") or raw.get("deck") or []
    strike_defend_left = 0
    starter_left = 0
    upgraded_final = 0
    final_cards = collections.Counter()
    for card in master_deck if isinstance(master_deck, list) else []:
        cid = clean_id(card)
        if not cid:
            continue
        final_cards[cid] += 1
        normalized = cid.upper().replace(" ", "_")
        if normalized.startswith("STRIKE") or normalized.startswith("DEFEND"):
            strike_defend_left += 1
        if "+" in normalized:
            upgraded_final += 1

    removals = len(raw.get("items_purged") or raw.get("cards_removed") or [])
    potion_uses = len(raw.get("potions_floor_usage") or raw.get("potions_used") or [])
    potions_discarded = len(raw.get("potions_discarded") or [])
    final_potions = len(raw.get("potions") or raw.get("current_potions") or [])
    gold_spent = raw.get("gold_spent") or 0
    if not gold_spent:
        # STS1 often lacks exact spend. Purchased item counts are still useful,
        # but avoid pretending we know the cost.
        gold_spent = 0

    character = clean_id(raw.get("character_chosen") or raw.get("player_class") or raw.get("character")) or "unknown"
    win = bool(raw.get("victory") if "victory" in raw else raw.get("win"))
    abandoned = bool(raw.get("abandoned") or raw.get("is_abandoned"))
    killed = clean_id(raw.get("killed_by") or raw.get("killed_by_encounter"))
    asc = raw.get("ascension_level") if "ascension_level" in raw else raw.get("ascension")
    acts = max(1, int(math.ceil((floors or 1) / 16.0)))

    return {
        "path": str(path),
        "game": classify_game(path, raw),
        "date": infer_date(raw, path),
        "win": win,
        "abandoned": abandoned,
        "ascension": asc,
        "floors": floors,
        "acts": acts,
        "characters": (character,),
        "killed_by": killed,
        "runtime_min": round((raw.get("playtime") or raw.get("run_time") or 0) / 60.0, 1),
        "map_counts": dict(map_counts),
        "elites_total": map_counts.get("elite", 0),
        "elites_act1": 0,  # STS1 path symbols do not always carry act boundaries cleanly here.
        "shops": map_counts.get("shop", 0),
        "rests": map_counts.get("rest_site", 0),
        "unknowns": map_counts.get("unknown", 0),
        "card_rewards": card_rewards,
        "card_picks": card_picks,
        "card_adds": max(0, len(master_deck) - 10) if isinstance(master_deck, list) else 0,
        "potion_uses": potion_uses,
        "potions_discarded": potions_discarded,
        "potion_choices": 0,
        "potion_picks": 0,
        "gold_spent": gold_spent,
        "hp_healed": 0,
        "damage_taken": 0,
        "deck_sizes": [len(master_deck)] if isinstance(master_deck, list) else [],
        "player_count": 1,
        "strike_defend_left": strike_defend_left,
        "starter_left": starter_left,
        "upgraded_final": upgraded_final,
        "final_potions": final_potions,
        "final_potion_slots": 0,
        "removals": removals,
        "rest_choices": dict(campfire),
        "picked_cards": dict(picked_cards),
        "card_removed": collections.Counter(raw.get("items_purged") or []).copy(),
        "upgrades": {},
        "relic_choices": {},
        "ancient_choices": {},
        "final_cards": dict(final_cards),
    }


def parse_run(raw: Dict[str, Any], path: Path) -> Dict[str, Any]:
    if "map_point_history" in raw or "players" in raw:
        return parse_sts2(raw, path)
    return parse_sts1(raw, path)


def load_runs(paths: List[Path]) -> Tuple[List[Dict[str, Any]], List[Path]]:
    runs: List[Dict[str, Any]] = []
    parsed_files: List[Path] = []
    seen_paths = set()
    seen_content = set()
    for root in paths:
        for f in iter_candidate_files(root):
            try:
                resolved = f.resolve()
            except Exception:
                resolved = f
            if str(resolved) in seen_paths:
                continue
            seen_paths.add(str(resolved))
            raw = load_json_file(f)
            if raw is None:
                continue
            # Steam can expose the same cloud save under multiple userdata roots.
            # De-duplicate by canonical JSON content so auto-discovery does not
            # turn one game into two conclusions wearing different hats.
            try:
                fingerprint = hashlib.sha1(
                    json.dumps(raw, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
                ).hexdigest()
            except Exception:
                fingerprint = None
            if fingerprint and fingerprint in seen_content:
                continue
            if fingerprint:
                seen_content.add(fingerprint)
            try:
                run = parse_run(raw, f)
            except Exception as exc:
                print(f"warning: failed to parse {f}: {exc}", file=sys.stderr)
                continue
            runs.append(run)
            parsed_files.append(f)
    runs.sort(key=lambda r: (r.get("date") or "", r.get("path") or ""))
    return runs, parsed_files


def counter_from_runs(runs: List[Dict[str, Any]], key: str) -> collections.Counter:
    c = collections.Counter()
    for r in runs:
        val = r.get(key)
        if isinstance(val, dict):
            c.update(val)
    return c


def subset_metrics(runs: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not runs:
        return {}
    return {
        "n": len(runs),
        "wins": sum(1 for r in runs if r.get("win")),
        "avg_floors": safe_mean(r.get("floors", 0) for r in runs),
        "median_floors": safe_median(r.get("floors", 0) for r in runs),
        "max_floors": max((r.get("floors", 0) for r in runs), default=0),
        "potions_per_floor": safe_mean((r.get("potion_uses", 0) / max(1, r.get("floors", 0))) for r in runs),
        "gold_per_floor": safe_mean((r.get("gold_spent", 0) / max(1, r.get("floors", 0))) for r in runs),
        "cards_gained_per_floor": safe_mean((r.get("card_adds", 0) / max(1, r.get("floors", 0))) for r in runs),
        "card_pick_rate": safe_mean((r.get("card_picks", 0) / max(1, r.get("card_rewards", 0))) for r in runs),
        "removals_per_player": safe_mean((r.get("removals", 0) / max(1, r.get("player_count", 1))) for r in runs),
        "strike_defend_per_player": safe_mean((r.get("strike_defend_left", 0) / max(1, r.get("player_count", 1))) for r in runs),
        "deck_per_player": safe_mean((sum(r.get("deck_sizes") or [0]) / max(1, len(r.get("deck_sizes") or [0]))) for r in runs),
        "final_potions_avg": safe_mean(r.get("final_potions", 0) for r in runs),
        "held_any_final_potion": sum(1 for r in runs if r.get("final_potions", 0) > 0),
        "avg_elites_total": safe_mean(r.get("elites_total", 0) for r in runs),
        "avg_elites_act1": safe_mean(r.get("elites_act1", 0) for r in runs),
        "avg_shops": safe_mean(r.get("shops", 0) for r in runs),
        "avg_rests": safe_mean(r.get("rests", 0) for r in runs),
        "smith_share": _smith_share(runs),
    }


def _smith_share(runs: List[Dict[str, Any]]) -> float:
    smith = heal = mend = rest = 0
    for r in runs:
        choices = r.get("rest_choices") or {}
        smith += choices.get("SMITH", 0) + choices.get("UPGRADE", 0)
        heal += choices.get("HEAL", 0)
        mend += choices.get("MEND", 0)
        rest += choices.get("REST", 0)
    denom = smith + heal + mend + rest
    return smith / denom if denom else 0.0


def build_summary(runs: List[Dict[str, Any]], recent_n: int) -> Dict[str, Any]:
    wins = [r for r in runs if r.get("win")]
    losses = [r for r in runs if not r.get("win") and not r.get("abandoned")]
    abandons = [r for r in runs if r.get("abandoned")]
    recent = runs[-recent_n:] if recent_n and len(runs) > recent_n else list(runs)
    recent_losses = [r for r in recent if not r.get("win") and not r.get("abandoned")]
    games = collections.Counter(r.get("game") for r in runs)
    parties = collections.Counter("+".join(r.get("characters") or ("unknown",)) for r in runs)
    deaths = collections.Counter(r.get("killed_by") for r in losses if r.get("killed_by"))
    asc = collections.Counter(str(r.get("ascension")) for r in runs)
    act_dist = collections.Counter(str(r.get("acts")) for r in runs)

    return {
        "run_count": len(runs),
        "games": dict(games),
        "date_range": [runs[0].get("date"), runs[-1].get("date")] if runs else [None, None],
        "wins": len(wins),
        "losses_non_abandon": len(losses),
        "abandons": len(abandons),
        "win_rate_all": pct(len(wins), len(runs)),
        "win_rate_non_abandon": pct(len(wins), len(wins) + len(losses)),
        "ascensions": dict(asc),
        "act_reached_distribution": dict(act_dist),
        "death_encounters": deaths.most_common(15),
        "parties": parties.most_common(15),
        "metrics": {
            "all": subset_metrics(runs),
            "wins": subset_metrics(wins),
            "losses_non_abandon": subset_metrics(losses),
            f"recent_{len(recent)}": subset_metrics(recent),
            f"recent_{len(recent)}_losses_non_abandon": subset_metrics(recent_losses),
        },
        "top_cards_picked": counter_from_runs(runs, "picked_cards").most_common(20),
        "top_cards_removed": counter_from_runs(runs, "card_removed").most_common(15),
        "top_upgrades": counter_from_runs(runs, "upgrades").most_common(15),
        "rest_choices": counter_from_runs(runs, "rest_choices").most_common(12),
        "ancient_choices": counter_from_runs(runs, "ancient_choices").most_common(12),
        "latest_runs": runs[-12:],
    }


def fmt(x: Any, digits: int = 2) -> str:
    if isinstance(x, float):
        return f"{x:.{digits}f}"
    return str(x)


def emit_subset_table(summary: Dict[str, Any]) -> List[str]:
    lines = []
    metrics = summary.get("metrics", {})
    ordered = [k for k in ("wins", "losses_non_abandon") if metrics.get(k)]
    ordered += [k for k in metrics if k.startswith("recent_") and k.endswith("losses_non_abandon")]
    if not ordered:
        return lines
    lines.append("## Normalized comparison")
    lines.append("")
    lines.append("| Subset | n | avg floor | potions/floor | final potions avg | gold/floor | removals/player | Strike/Defend/player | deck/player | card pick rate |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key in ordered:
        m = metrics[key]
        lines.append(
            f"| {key} | {m.get('n', 0)} | {fmt(m.get('avg_floors', 0), 1)} | "
            f"{fmt(m.get('potions_per_floor', 0), 3)} | {fmt(m.get('final_potions_avg', 0), 2)} | "
            f"{fmt(m.get('gold_per_floor', 0), 2)} | {fmt(m.get('removals_per_player', 0), 2)} | "
            f"{fmt(m.get('strike_defend_per_player', 0), 2)} | {fmt(m.get('deck_per_player', 0), 1)} | "
            f"{fmt(100*m.get('card_pick_rate', 0), 1)}% |"
        )
    lines.append("")
    return lines


def coaching_notes(summary: Dict[str, Any]) -> List[str]:
    notes: List[str] = []
    metrics = summary.get("metrics", {})
    wins = metrics.get("wins") or {}
    losses = metrics.get("losses_non_abandon") or {}
    recent_loss_key = next((k for k in metrics if k.startswith("recent_") and k.endswith("losses_non_abandon")), None)
    recent_losses = metrics.get(recent_loss_key or "") or {}

    if losses:
        held_any = losses.get("held_any_final_potion", 0)
        if held_any >= max(2, 0.4 * losses.get("n", 0)):
            notes.append(
                f"Potion timing is a likely leak: {held_any}/{losses.get('n', 0)} non-abandon losses ended while holding at least one potion. In dangerous Act 2 hallways, spend a potion before the fight becomes a campfire tax."
            )
        if wins and wins.get("potions_per_floor", 0) > losses.get("potions_per_floor", 0) * 1.25:
            notes.append(
                f"Winning runs used potions more often ({wins.get('potions_per_floor', 0):.3f}/floor) than losses ({losses.get('potions_per_floor', 0):.3f}/floor). That is not proof by itself, but it is a very suspicious footprint."
            )
        if wins and wins.get("gold_per_floor", 0) > losses.get("gold_per_floor", 0) * 1.4 and wins.get("gold_per_floor", 0) > 0:
            notes.append(
                f"Shop conversion looks underused in losses: wins spent about {wins.get('gold_per_floor', 0):.1f} gold/floor vs {losses.get('gold_per_floor', 0):.1f} in non-abandon losses. Prioritize removals, immediate power, and pre-elite/boss potions."
            )
        if wins and wins.get("removals_per_player", 0) > losses.get("removals_per_player", 0) * 1.25:
            notes.append(
                f"Wins removed more bad cards ({wins.get('removals_per_player', 0):.2f}/player) than losses ({losses.get('removals_per_player', 0):.2f}/player). Treat removals as real power, not cosmetic deck hygiene."
            )
        if wins and losses.get("strike_defend_per_player", 0) > wins.get("strike_defend_per_player", 0) + 1.0:
            notes.append(
                f"Loss decks kept more starter attacks/blocks ({losses.get('strike_defend_per_player', 0):.1f}/player) than wins ({wins.get('strike_defend_per_player', 0):.1f}/player). That usually means weaker late Act 1 and Act 2 draws."
            )
        if recent_losses and 17 <= recent_losses.get("avg_floors", 0) <= 28:
            notes.append(
                f"Recent non-abandon losses cluster around floor {recent_losses.get('avg_floors', 0):.1f}, which suggests the Act 2 transition is the exam you are failing most often: multi-enemy pressure, frontload, and scaling block."
            )
        if losses.get("avg_elites_act1", 0) > wins.get("avg_elites_act1", 0) + 0.75 and wins:
            notes.append(
                "Losses appear to take more Act 1 elite pressure than wins. Take elites when the deck has earned them; optionality beats bravery with a spreadsheet costume."
            )
        elif wins and wins.get("avg_elites_total", 0) > losses.get("avg_elites_total", 0) * 1.3:
            notes.append(
                f"Elites are probably not the enemy: wins averaged {wins.get('avg_elites_total', 0):.2f} total elites vs {losses.get('avg_elites_total', 0):.2f} in losses. The issue is elite timing and preparation, not relic greed in itself."
            )

    if not notes:
        notes.append(
            "No single leak dominates from the available files. Review the normalized table and latest deaths, then test one hypothesis for the next 5 runs rather than changing everything at once."
        )
    return notes


def emit_markdown(summary: Dict[str, Any], roots: List[Path]) -> str:
    lines: List[str] = []
    lines.append("# Slay the Spire Run Coach Report")
    lines.append("")
    lines.append("## Data inspected")
    lines.append("")
    lines.append(f"- Run roots: {', '.join(str(p) for p in roots) if roots else 'none'}")
    lines.append(f"- Runs parsed: {summary['run_count']}")
    if summary["games"]:
        lines.append(f"- Games: {summary['games']}")
    lines.append(f"- Date range: {summary['date_range'][0]} to {summary['date_range'][1]}")
    lines.append(f"- Wins / non-abandon losses / abandons: {summary['wins']} / {summary['losses_non_abandon']} / {summary['abandons']}")
    lines.append(f"- Win rate: {summary['win_rate_all']:.1f}% overall; {summary['win_rate_non_abandon']:.1f}% excluding abandons")
    lines.append(f"- Ascensions: {summary['ascensions']}")
    lines.append(f"- Act-depth distribution: {summary['act_reached_distribution']}")
    lines.append("")

    lines.extend(emit_subset_table(summary))

    lines.append("## Common deaths and parties")
    lines.append("")
    lines.append(f"- Top death encounters: {summary['death_encounters'][:10]}")
    lines.append(f"- Top parties/characters: {summary['parties'][:10]}")
    lines.append("")

    lines.append("## Draft / deck signals")
    lines.append("")
    lines.append(f"- Top picked cards: {summary['top_cards_picked'][:15]}")
    lines.append(f"- Top removed cards: {summary['top_cards_removed'][:12]}")
    if summary.get("top_upgrades"):
        lines.append(f"- Top upgrades: {summary['top_upgrades'][:12]}")
    if summary.get("rest_choices"):
        lines.append(f"- Rest choices: {summary['rest_choices'][:12]}")
    lines.append("")

    lines.append("## Coaching hypotheses")
    lines.append("")
    for i, note in enumerate(coaching_notes(summary), 1):
        lines.append(f"{i}. {note}")
    lines.append("")

    lines.append("## Latest runs")
    lines.append("")
    lines.append("| Date | Result | Asc | Floors | Party | Death | Elites | Shops | Decks | Potions used/final | Gold spent |")
    lines.append("|---|---|---:|---:|---|---|---:|---:|---|---|---:|")
    for r in summary.get("latest_runs") or []:
        result = "WIN" if r.get("win") else ("abandon" if r.get("abandoned") else "loss")
        party = "+".join(r.get("characters") or ("unknown",))
        decks = "/".join(str(x) for x in (r.get("deck_sizes") or [])) or "?"
        pot = f"{r.get('potion_uses', 0)}/{r.get('final_potions', 0)}"
        lines.append(
            f"| {r.get('date')} | {result} | {r.get('ascension')} | {r.get('floors')} | {party} | "
            f"{r.get('killed_by')} | {r.get('elites_total')} | {r.get('shops')} | {decks} | {pot} | {r.get('gold_spent', 0)} |"
        )
    lines.append("")

    lines.append("## Next-run protocol")
    lines.append("")
    lines.append("- Before Act 2, name your answer to multi-enemy pressure: AoE/frontload, Weak/Vulnerable, scaling block, or draw into those pieces.")
    lines.append("- Assign potions to concrete failure modes before elites and bosses; if the failure mode appears, use the potion.")
    lines.append("- At shops, convert gold into removals, immediate power, or fight-saving potions. Do not merely admire the merchandise.")
    lines.append("- Skip speculative cards unless they solve the next danger window or complete an already-real engine.")
    lines.append("- After a loss, check: potion held at death, starter cards remaining, and whether the deck had a turn-3 answer to the killing fight.")
    lines.append("")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Analyze Slay the Spire run-history files and emit coaching notes.")
    parser.add_argument("--path", action="append", help="Run-history directory or file. May be passed multiple times.")
    parser.add_argument("--recent", type=int, default=15, help="How many latest runs to use for recent-run metrics. Default: 15.")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON instead of Markdown.")
    parser.add_argument("--list-paths", action="store_true", help="Only print auto-discovered candidate roots.")
    args = parser.parse_args(argv)

    roots = [Path(p).expanduser() for p in args.path] if args.path else discover_paths()
    if args.list_paths:
        for root in roots:
            print(root)
        return 0
    if not roots:
        print("No run-history roots found. Pass --path /path/to/runs or set STS_RUN_HISTORY_PATH.", file=sys.stderr)
        return 2

    runs, files = load_runs(roots)
    if not runs:
        print("Found candidate roots but no parseable run files. Pass --path to the exact history/runs folder.", file=sys.stderr)
        for root in roots:
            print(f"candidate: {root}", file=sys.stderr)
        return 3

    summary = build_summary(runs, args.recent)
    if args.json:
        payload = {
            "roots": [str(p) for p in roots],
            "parsed_files": [str(p) for p in files],
            "summary": summary,
        }
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(emit_markdown(summary, roots))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
