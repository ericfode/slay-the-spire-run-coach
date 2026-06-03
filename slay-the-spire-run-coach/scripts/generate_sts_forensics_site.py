#!/usr/bin/env python3
"""Generate a local Slay the Spire / STS2 save-forensics dashboard.

Reads local .run/.json run-history files and writes a self-contained static
website plus a data.json artifact. The script is dependency-free and does not
modify game saves.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import html
import json
import math
import os
from pathlib import Path
import statistics
from typing import Any, Dict, Iterable, List, Optional, Tuple

APPIDS = {
    "646570": "Slay the Spire",
    "2868840": "Slay the Spire 2",
}

ID_PREFIXES = (
    "CHARACTER.", "CARD.", "RELIC.", "POTION.", "ENCOUNTER.", "MONSTER.",
    "ACT.", "REST.", "EVENT.", "BOSS.", "ENCHANTMENT.", "BADGE.",
)

ROOM_LABELS = {
    "monster": "Hallway",
    "unknown": "Unknown / Event",
    "shop": "Shop",
    "elite": "Elite",
    "rest_site": "Rest Site",
    "treasure": "Treasure",
    "boss": "Boss",
    "ancient": "Ancient",
}

STARTER_PREFIXES = (
    "STRIKE_",
    "DEFEND_",
)

CURSE_LIKE = {
    "GUILTY", "REGRET", "CLUMSY", "PAIN", "DOUBT", "SHAME", "WRITHE",
    "INJURY", "NORMALITY", "DECAY", "PARASITE", "ASCENDERS_BANE",
}


def clean_id(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, dict):
        for key in ("id", "choice", "TextKey", "key", "picked"):
            if value.get(key) is not None:
                return clean_id(value.get(key))
        title = value.get("title")
        if isinstance(title, dict):
            return clean_id(title.get("key"))
        return None
    if not isinstance(value, str):
        value = str(value)
    for prefix in ID_PREFIXES:
        if value.startswith(prefix):
            value = value[len(prefix):]
            break
    if value == "NONE.NONE":
        return "NONE"
    return value


def item_id(x: Any) -> Optional[str]:
    if x is None:
        return None
    if isinstance(x, str):
        return clean_id(x)
    if not isinstance(x, dict):
        return clean_id(str(x))
    for key in ("id", "choice", "TextKey", "choice_id", "key", "picked"):
        if x.get(key) is not None:
            return clean_id(x.get(key))
    for key in ("card", "relic", "potion", "original_card", "final_card"):
        y = x.get(key)
        if isinstance(y, dict):
            return item_id(y)
        if isinstance(y, str):
            return clean_id(y)
    title = x.get("title")
    if isinstance(title, dict):
        return clean_id(title.get("key"))
    if isinstance(title, str):
        return clean_id(title)
    return None


def display_id(value: Any) -> str:
    raw = clean_id(value) or "—"
    text = raw
    if ".pages." in text and ".options." in text:
        event = text.split(".pages.", 1)[0]
        opt = text.split(".options.", 1)[1].split(".title", 1)[0]
        opt = opt.split(".")[-1]
        text = f"{event} → {opt}"
    elif text.endswith(".title"):
        text = text[:-6]
    text = text.replace("_", " ").replace(".", " · ")
    return " ".join(word.capitalize() if not word.isupper() else word for word in text.split())


def timestamp_to_date(ts: Any) -> Optional[str]:
    try:
        ts_i = int(ts)
    except Exception:
        return None
    if ts_i <= 0:
        return None
    try:
        return dt.datetime.fromtimestamp(ts_i).strftime("%Y-%m-%d")
    except Exception:
        return None


def infer_date(raw: Dict[str, Any], path: Path) -> str:
    for key in ("start_time", "timestamp", "local_time", "playtime"):
        date = timestamp_to_date(raw.get(key))
        if date:
            return date
    try:
        return timestamp_to_date(int(path.stem)) or "unknown"
    except Exception:
        pass
    try:
        return dt.datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d")
    except Exception:
        return "unknown"


def safe_num(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except Exception:
        return default


def safe_int(value: Any, default: int = 0) -> int:
    try:
        if value is None:
            return default
        return int(value)
    except Exception:
        return default


def mean(values: Iterable[float]) -> float:
    vals = [float(v) for v in values if v is not None and not math.isnan(float(v))]
    return statistics.mean(vals) if vals else 0.0


def median(values: Iterable[float]) -> float:
    vals = [float(v) for v in values if v is not None and not math.isnan(float(v))]
    return statistics.median(vals) if vals else 0.0


def pct(n: float, d: float) -> float:
    return 100.0 * n / d if d else 0.0


def was_picked(x: Any) -> bool:
    return isinstance(x, dict) and (x.get("was_picked") is True or x.get("was_chosen") is True)


def card_summary(card: Any) -> Dict[str, Any]:
    if isinstance(card, str):
        return {"id": clean_id(card), "display": display_id(card), "upgrade": 0, "floor": None, "enchantment": None, "enchant_amount": None}
    if not isinstance(card, dict):
        cid = clean_id(card)
        return {"id": cid, "display": display_id(cid), "upgrade": 0, "floor": None, "enchantment": None, "enchant_amount": None}
    cid = clean_id(card.get("id"))
    enchantment = card.get("enchantment") or {}
    return {
        "id": cid,
        "display": display_id(cid),
        "upgrade": safe_int(card.get("current_upgrade_level"), 0),
        "floor": card.get("floor_added_to_deck"),
        "enchantment": clean_id(enchantment.get("id")) if isinstance(enchantment, dict) else clean_id(enchantment),
        "enchant_amount": enchantment.get("amount") if isinstance(enchantment, dict) else None,
        "props": card.get("props") if isinstance(card.get("props"), dict) else None,
    }


def variable_value(v: Any) -> Any:
    if not isinstance(v, dict):
        return clean_id(v)
    typ = v.get("type")
    s = v.get("string_value")
    b = v.get("bool_value")
    d = v.get("decimal_value")
    if isinstance(s, str) and s and s not in {"0", "0.0", "False", "false"}:
        return clean_id(s)
    if typ and "Bool" in str(typ):
        return bool(b)
    if d is not None:
        try:
            if float(d).is_integer():
                return int(d)
            return float(d)
        except Exception:
            return d
    if b not in (None, False):
        return bool(b)
    return s


def compact_variables(raw: Any, max_items: int = 6) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    out: Dict[str, Any] = {}
    for key, value in list(raw.items())[:max_items]:
        out[key] = variable_value(value)
    return out


def variables_to_text(vars_map: Dict[str, Any]) -> str:
    if not vars_map:
        return ""
    parts = []
    for key, value in vars_map.items():
        if isinstance(value, str):
            value = display_id(value) if any(value.startswith(prefix) for prefix in ("CARD.", "RELIC.", "POTION.", "EVENT.")) else display_id(value)
        parts.append(f"{key}: {value}")
    return "; ".join(parts)


def iter_candidate_files(root: Path) -> Iterable[Path]:
    if root.is_file():
        yield root
        return
    if not root.exists():
        return
    for path in root.rglob("*"):
        if not path.is_file() or path.name.startswith("."):
            continue
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if size <= 0 or size > 5_000_000:
            continue
        if path.suffix.lower() in {".run", ".json"} or not path.suffix:
            yield path


def discover_roots() -> List[Path]:
    home = Path.home()
    roots: List[Path] = []
    env_path = os.environ.get("STS_RUN_HISTORY_PATH")
    if env_path:
        roots.append(Path(env_path).expanduser())
    steam_root = home / "Library/Application Support/Steam/userdata"
    if steam_root.exists():
        for appid in APPIDS:
            for remote in steam_root.glob(f"*/{appid}/remote"):
                roots.extend(remote.glob("profile*/saves/history"))
                roots.extend(remote.glob("**/history"))
                roots.extend(remote.glob("runs"))
                roots.extend(remote.glob("**/runs"))
                roots.append(remote)
    roots.extend([
        home / "Library/Application Support/SlayTheSpire/runs",
        home / "Library/Application Support/Mega Crit/SlayTheSpire/runs",
        home / ".config/SlayTheSpire/runs",
        home / ".local/share/SlayTheSpire/runs",
    ])
    seen = set()
    out: List[Path] = []
    for root in roots:
        root = root.expanduser()
        key = str(root.resolve()) if root.exists() else str(root)
        if key in seen:
            continue
        seen.add(key)
        if root.exists():
            out.append(root)
    return out


def load_runs(roots: List[Path]) -> List[Tuple[Path, Dict[str, Any]]]:
    runs: List[Tuple[Path, Dict[str, Any]]] = []
    seen = set()
    for root in roots:
        for path in iter_candidate_files(root):
            try:
                resolved = str(path.resolve())
            except Exception:
                resolved = str(path)
            if resolved in seen:
                continue
            seen.add(resolved)
            try:
                text = path.read_text(encoding="utf-8", errors="replace").strip()
                if not text or not text.startswith("{"):
                    continue
                raw = json.loads(text)
            except Exception:
                continue
            if isinstance(raw, dict) and ("map_point_history" in raw or "path_per_floor" in raw or "players" in raw):
                runs.append((path, raw))
    runs.sort(key=lambda pr: (safe_int(pr[1].get("start_time"), safe_int(pr[0].stem, 0)), str(pr[0])))
    return runs


def player_character_map(players: List[Dict[str, Any]]) -> Dict[Any, str]:
    mapping: Dict[Any, str] = {}
    for idx, pl in enumerate(players):
        char = clean_id(pl.get("character")) or f"PLAYER_{idx + 1}"
        pid = pl.get("id", idx)
        mapping[pid] = char
        mapping[idx] = char
    return mapping


def parse_run(path: Path, raw: Dict[str, Any]) -> Dict[str, Any]:
    game = "Slay the Spire 2" if "map_point_history" in raw and "players" in raw else "Slay the Spire"
    players_raw = raw.get("players") or []
    if not isinstance(players_raw, list):
        players_raw = []
    player_map = player_character_map(players_raw)
    player_summaries: List[Dict[str, Any]] = []
    final_potions: List[str] = []
    final_relics: List[str] = []
    final_badges: List[str] = []
    final_cards_flat: List[Dict[str, Any]] = []

    for idx, pl in enumerate(players_raw):
        if not isinstance(pl, dict):
            continue
        char = clean_id(pl.get("character")) or f"PLAYER_{idx + 1}"
        deck = [card_summary(c) for c in (pl.get("deck") or [])]
        relics = [item_id(r) for r in (pl.get("relics") or []) if item_id(r)]
        potions = [item_id(p) for p in (pl.get("potions") or []) if item_id(p)]
        badges = [item_id(b) for b in (pl.get("badges") or []) if item_id(b)]
        starter_count = sum(1 for c in deck if c.get("id") and c["id"].startswith(STARTER_PREFIXES))
        curse_count = sum(1 for c in deck if c.get("id") in CURSE_LIKE or (c.get("id") or "").endswith("CURSE"))
        upgraded = sum(1 for c in deck if safe_int(c.get("upgrade"), 0) > 0)
        enchanted = sum(1 for c in deck if c.get("enchantment"))
        for c in deck:
            final_cards_flat.append({**c, "character": char})
        final_potions.extend(potions)
        final_relics.extend(relics)
        final_badges.extend(badges)
        player_summaries.append({
            "id": pl.get("id", idx),
            "character": char,
            "deck_size": len(deck),
            "starter_count": starter_count,
            "curse_count": curse_count,
            "upgraded_count": upgraded,
            "enchanted_count": enchanted,
            "relic_count": len(relics),
            "potion_count": len(potions),
            "potion_slots": safe_int(pl.get("max_potion_slot_count"), 0),
            "deck": deck,
            "relics": relics,
            "potions": potions,
            "badges": badges,
        })

    nodes: List[Dict[str, Any]] = []
    timeline_events: List[Dict[str, Any]] = []
    ancient_records: List[Dict[str, Any]] = []
    event_records: List[Dict[str, Any]] = []
    potion_records: List[Dict[str, Any]] = []
    shop_records: List[Dict[str, Any]] = []
    rest_records: List[Dict[str, Any]] = []
    relic_choice_records: List[Dict[str, Any]] = []
    card_choice_records: List[Dict[str, Any]] = []
    mutation_records: List[Dict[str, Any]] = []
    elite_records: List[Dict[str, Any]] = []

    totals = collections.Counter()
    path_counts = collections.Counter()
    act_counts: Dict[int, collections.Counter] = collections.defaultdict(collections.Counter)
    prev_by_player: Dict[Any, Dict[str, Any]] = {}
    floor_global = 0

    map_history = raw.get("map_point_history") or []
    if not isinstance(map_history, list):
        map_history = []

    for act_index, act in enumerate(map_history, 1):
        if not isinstance(act, list):
            continue
        for act_floor, mp in enumerate(act, 1):
            if not isinstance(mp, dict):
                continue
            floor_global += 1
            room = mp.get("map_point_type") or "unknown"
            path_counts[room] += 1
            act_counts[act_index][room] += 1
            stats = mp.get("player_stats") or mp.get("player_state") or []
            if not isinstance(stats, list):
                stats = []

            node_players: List[Dict[str, Any]] = []
            node_counter = collections.Counter()
            node_items = {
                "cards_gained": [], "cards_removed": [], "upgraded_cards": [], "downgraded_cards": [],
                "potion_used": [], "potion_discarded": [], "bought_potions": [], "bought_relics": [],
                "bought_colorless": [], "relics_removed": [], "rest_choices": [], "event_choices": [],
                "ancient_choices": [], "relic_choices": [], "card_picks": [], "potion_picks": [],
            }

            for ps_index, ps in enumerate(stats):
                if not isinstance(ps, dict):
                    continue
                pid = ps.get("player_id", ps_index)
                character = player_map.get(pid) or player_map.get(ps_index) or f"PLAYER_{ps_index + 1}"
                prev = prev_by_player.get(pid) or {}
                hp = safe_num(ps.get("current_hp"), 0)
                max_hp = safe_num(ps.get("max_hp"), 0)
                hp_pct = hp / max_hp if max_hp else None
                prev_hp = prev.get("current_hp")
                prev_gold = prev.get("current_gold")
                gold = safe_num(ps.get("current_gold"), 0)
                damage = safe_num(ps.get("damage_taken"), 0)
                healed = safe_num(ps.get("hp_healed"), 0)
                spent = safe_num(ps.get("gold_spent"), 0)
                gained = safe_num(ps.get("gold_gained"), 0)
                lost = safe_num(ps.get("gold_lost"), 0) + safe_num(ps.get("gold_stolen"), 0)

                node_counter["damage_taken"] += damage
                node_counter["hp_healed"] += healed
                node_counter["gold_spent"] += spent
                node_counter["gold_gained"] += gained
                node_counter["gold_lost"] += lost
                totals["damage_taken"] += damage
                totals["hp_healed"] += healed
                totals["gold_spent"] += spent
                totals["gold_gained"] += gained
                totals["gold_lost"] += lost
                totals["max_hp_gained"] += safe_num(ps.get("max_hp_gained"), 0)
                totals["max_hp_lost"] += safe_num(ps.get("max_hp_lost"), 0)

                player_node = {
                    "player_id": pid,
                    "character": character,
                    "current_hp": hp,
                    "max_hp": max_hp,
                    "hp_pct": hp_pct,
                    "prev_hp": prev_hp,
                    "prev_gold": prev_gold,
                    "current_gold": gold,
                    "damage_taken": damage,
                    "hp_healed": healed,
                    "gold_gained": gained,
                    "gold_spent": spent,
                    "gold_lost": lost,
                    "max_hp_gained": safe_num(ps.get("max_hp_gained"), 0),
                    "max_hp_lost": safe_num(ps.get("max_hp_lost"), 0),
                }
                node_players.append(player_node)

                def append_record(kind: str, value: Any, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
                    rec = {
                        "run_id": path.stem,
                        "date": infer_date(raw, path),
                        "outcome": "win" if raw.get("win") else ("abandon" if raw.get("was_abandoned") else "loss"),
                        "ascension": raw.get("ascension"),
                        "act": act_index,
                        "act_floor": act_floor,
                        "floor": floor_global,
                        "room": room,
                        "player": character,
                        "kind": kind,
                        "id": clean_id(value),
                        "display": display_id(value),
                    }
                    if extra:
                        rec.update(extra)
                    return rec

                for key in ("potion_used", "potion_discarded", "bought_potions"):
                    values = [item_id(x) for x in (ps.get(key) or []) if item_id(x)]
                    node_items[key].extend(values)
                    totals[key] += len(values)
                    for value in values:
                        potion_records.append(append_record(key, value))
                for key in ("bought_relics", "bought_colorless", "relics_removed"):
                    values = [item_id(x) for x in (ps.get(key) or []) if item_id(x)]
                    node_items[key].extend(values)
                    totals[key] += len(values)
                    for value in values:
                        mutation_records.append(append_record(key, value))
                for key in ("cards_gained", "cards_removed"):
                    cards = [card_summary(x) for x in (ps.get(key) or [])]
                    node_items[key].extend([c["id"] for c in cards if c.get("id")])
                    totals[key] += len(cards)
                    for c in cards:
                        if c.get("id"):
                            mutation_records.append(append_record(key, c["id"], {"card": c}))
                for key in ("upgraded_cards", "downgraded_cards", "rest_site_choices"):
                    values = [item_id(x) for x in (ps.get(key) or []) if item_id(x)]
                    if key == "rest_site_choices":
                        node_items["rest_choices"].extend(values)
                    else:
                        node_items[key].extend(values)
                    totals[key] += len(values)
                    for value in values:
                        mutation_records.append(append_record(key, value))

                for transform in (ps.get("cards_transformed") or []):
                    if not isinstance(transform, dict):
                        continue
                    original = card_summary(transform.get("original_card"))
                    final = card_summary(transform.get("final_card"))
                    totals["cards_transformed"] += 1
                    mutation_records.append(append_record("cards_transformed", final.get("id"), {
                        "original": original.get("id"),
                        "original_display": display_id(original.get("id")),
                        "final": final.get("id"),
                        "final_display": display_id(final.get("id")),
                    }))

                for enchanted in (ps.get("cards_enchanted") or []):
                    if not isinstance(enchanted, dict):
                        continue
                    c = card_summary(enchanted.get("card"))
                    enchantment = enchanted.get("enchantment")
                    if isinstance(enchantment, dict):
                        enchantment_id = clean_id(enchantment.get("id"))
                    else:
                        enchantment_id = clean_id(enchantment) or c.get("enchantment")
                    totals["cards_enchanted"] += 1
                    mutation_records.append(append_record("cards_enchanted", c.get("id"), {
                        "card": c,
                        "enchantment": enchantment_id,
                        "enchantment_display": display_id(enchantment_id),
                    }))

                choices = ps.get("card_choices") or []
                if choices:
                    totals["card_rewards"] += 1
                    offered = [item_id(x.get("card")) for x in choices if isinstance(x, dict) and item_id(x.get("card"))]
                    picked = [item_id(x.get("card")) for x in choices if was_picked(x) and item_id(x.get("card"))]
                    totals["card_options"] += len(offered)
                    totals["card_picks"] += len(picked)
                    node_items["card_picks"].extend(picked)
                    for value in offered:
                        card_choice_records.append(append_record("card_offer", value, {"picked": value in picked, "offered": offered}))

                pchoices = ps.get("potion_choices") or []
                if pchoices:
                    totals["potion_choices"] += 1
                    offered = [item_id(x.get("choice") if isinstance(x, dict) else x) for x in pchoices if item_id(x.get("choice") if isinstance(x, dict) else x)]
                    picked = [item_id(x.get("choice") if isinstance(x, dict) else x) for x in pchoices if was_picked(x) and item_id(x.get("choice") if isinstance(x, dict) else x)]
                    totals["potion_options"] += len(offered)
                    totals["potion_picks"] += len(picked)
                    node_items["potion_picks"].extend(picked)
                    for value in offered:
                        potion_records.append(append_record("potion_offer", value, {"picked": value in picked, "offered": offered}))

                rchoices = ps.get("relic_choices") or []
                if rchoices:
                    totals["relic_choices"] += 1
                    offered = [item_id(x.get("choice") if isinstance(x, dict) else x) for x in rchoices if item_id(x.get("choice") if isinstance(x, dict) else x)]
                    picked = [item_id(x.get("choice") if isinstance(x, dict) else x) for x in rchoices if was_picked(x) and item_id(x.get("choice") if isinstance(x, dict) else x)]
                    node_items["relic_choices"].extend(picked)
                    for value in offered:
                        relic_choice_records.append(append_record("relic_offer", value, {"picked": value in picked, "offered": offered}))

                for event_choice in (ps.get("event_choices") or []):
                    if not isinstance(event_choice, dict):
                        continue
                    title = event_choice.get("title")
                    title_id = clean_id(title.get("key")) if isinstance(title, dict) else clean_id(title)
                    vars_map = compact_variables(event_choice.get("variables"), max_items=10)
                    rec = append_record("event_choice", title_id, {
                        "variables": vars_map,
                        "variables_text": variables_to_text(vars_map),
                    })
                    event_records.append(rec)
                    node_items["event_choices"].append(title_id)
                    totals["event_choices"] += 1

                ancient = ps.get("ancient_choice") or []
                if ancient:
                    offered = []
                    picked = []
                    for choice in ancient:
                        cid = item_id(choice)
                        if cid:
                            offered.append(cid)
                            if was_picked(choice):
                                picked.append(cid)
                    for value in offered:
                        ancient_records.append(append_record("ancient_choice", value, {"picked": value in picked, "offered": offered}))
                    node_items["ancient_choices"].extend(picked)
                    totals["ancient_choices"] += 1

                if ps.get("completed_quests"):
                    for quest in ps.get("completed_quests") or []:
                        mutation_records.append(append_record("completed_quest", item_id(quest)))
                        totals["completed_quests"] += 1

                prev_by_player[pid] = {
                    "current_hp": hp,
                    "max_hp": max_hp,
                    "current_gold": gold,
                    "hp_pct": hp_pct,
                }

            hp_values = [p.get("current_hp") for p in node_players if p.get("current_hp") is not None]
            max_hp_values = [p.get("max_hp") for p in node_players if p.get("max_hp") is not None]
            gold_values = [p.get("current_gold") for p in node_players if p.get("current_gold") is not None]
            hp_sum = sum(hp_values)
            max_hp_sum = sum(max_hp_values)
            summary = {
                "current_hp": hp_sum,
                "max_hp": max_hp_sum,
                "hp_pct": hp_sum / max_hp_sum if max_hp_sum else None,
                "current_gold": sum(gold_values),
                "damage_taken": node_counter["damage_taken"],
                "hp_healed": node_counter["hp_healed"],
                "gold_spent": node_counter["gold_spent"],
                "gold_gained": node_counter["gold_gained"],
                "gold_lost": node_counter["gold_lost"],
            }
            node = {
                "run_id": path.stem,
                "act": act_index,
                "act_floor": act_floor,
                "floor": floor_global,
                "room": room,
                "room_label": ROOM_LABELS.get(room, display_id(room)),
                "summary": summary,
                "players": node_players,
                "items": node_items,
            }
            nodes.append(node)

            if room == "shop":
                entry_gold_values = [p.get("prev_gold") for p in node_players if p.get("prev_gold") is not None]
                rec = {
                    "run_id": path.stem,
                    "date": infer_date(raw, path),
                    "outcome": "win" if raw.get("win") else ("abandon" if raw.get("was_abandoned") else "loss"),
                    "ascension": raw.get("ascension"),
                    "act": act_index,
                    "floor": floor_global,
                    "entry_gold": sum(entry_gold_values) if entry_gold_values else None,
                    "spent": summary["gold_spent"],
                    "after_gold": summary["current_gold"],
                    "bought_relics": node_items["bought_relics"],
                    "bought_potions": node_items["bought_potions"],
                    "bought_colorless": node_items["bought_colorless"],
                    "cards_removed": node_items["cards_removed"],
                }
                rec["high_gold_low_spend"] = bool(rec["entry_gold"] is not None and rec["entry_gold"] >= 150 and rec["spent"] < 75)
                rec["display"] = f"F{floor_global} A{act_index} shop"
                shop_records.append(rec)
            if room == "rest_site":
                choices = node_items["rest_choices"]
                upgraded = node_items["upgraded_cards"]
                rec = {
                    "run_id": path.stem,
                    "date": infer_date(raw, path),
                    "outcome": "win" if raw.get("win") else ("abandon" if raw.get("was_abandoned") else "loss"),
                    "ascension": raw.get("ascension"),
                    "act": act_index,
                    "floor": floor_global,
                    "choices": choices,
                    "upgraded_cards": upgraded,
                    "hp_healed": summary["hp_healed"],
                    "damage_previous_node": nodes[-2]["summary"]["damage_taken"] if len(nodes) > 1 else None,
                    "campfire_tax": bool(any(c in {"HEAL", "MEND"} for c in choices) or summary["hp_healed"] > 0),
                }
                rest_records.append(rec)
            if room == "elite":
                prev_node = nodes[-2] if len(nodes) > 1 else None
                rec = {
                    "run_id": path.stem,
                    "date": infer_date(raw, path),
                    "outcome": "win" if raw.get("win") else ("abandon" if raw.get("was_abandoned") else "loss"),
                    "ascension": raw.get("ascension"),
                    "act": act_index,
                    "floor": floor_global,
                    "entry_hp_pct": (prev_node or {}).get("summary", {}).get("hp_pct"),
                    "damage_taken": summary["damage_taken"],
                    "potions_used": node_items["potion_used"],
                    "cards_gained": node_items["cards_gained"],
                    "relics_picked": node_items["relic_choices"],
                }
                elite_records.append(rec)

            if any(node_items[k] for k in node_items):
                timeline_events.append({
                    "run_id": path.stem,
                    "date": infer_date(raw, path),
                    "outcome": "win" if raw.get("win") else ("abandon" if raw.get("was_abandoned") else "loss"),
                    "act": act_index,
                    "floor": floor_global,
                    "room": room,
                    "items": node_items,
                    "summary": summary,
                })

    outcome = "win" if raw.get("win") else ("abandon" if raw.get("was_abandoned") else "loss")
    party = "+".join([p["character"] for p in player_summaries]) or clean_id(raw.get("character_chosen")) or "UNKNOWN"
    floors = len(nodes) or safe_int(raw.get("floor_reached"), 0)
    death = clean_id(raw.get("killed_by_encounter")) or clean_id(raw.get("killed_by_event"))
    if death == "NONE":
        death = None
    death_node = nodes[-1] if nodes and outcome == "loss" else None

    path_sequence = [n["room"] for n in nodes]
    act1_nodes = [n for n in nodes if n["act"] == 1]
    first_elite_index = next((i for i, n in enumerate(act1_nodes) if n["room"] == "elite"), None)
    if first_elite_index is not None:
        before_elite = act1_nodes[:first_elite_index]
        first_elite_node = act1_nodes[first_elite_index]
        prev = nodes[nodes.index(first_elite_node) - 1] if nodes.index(first_elite_node) > 0 else None
        first_elite = {
            "floor": first_elite_node["floor"],
            "act_floor": first_elite_node["act_floor"],
            "fights_before": sum(1 for n in before_elite if n["room"] == "monster"),
            "rests_before": sum(1 for n in before_elite if n["room"] == "rest_site"),
            "shops_before": sum(1 for n in before_elite if n["room"] == "shop"),
            "unknowns_before": sum(1 for n in before_elite if n["room"] == "unknown"),
            "entry_hp_pct": (prev or {}).get("summary", {}).get("hp_pct"),
        }
    else:
        first_elite = None

    run = {
        "id": path.stem,
        "file": str(path),
        "game": game,
        "date": infer_date(raw, path),
        "timestamp": safe_int(raw.get("start_time"), safe_int(path.stem, 0)),
        "seed": raw.get("seed"),
        "build_id": raw.get("build_id"),
        "schema_version": raw.get("schema_version"),
        "platform_type": raw.get("platform_type"),
        "game_mode": raw.get("game_mode"),
        "modifiers": raw.get("modifiers") or [],
        "ascension": raw.get("ascension"),
        "win": bool(raw.get("win")),
        "abandoned": bool(raw.get("was_abandoned")),
        "outcome": outcome,
        "floors": floors,
        "acts": [clean_id(a) for a in (raw.get("acts") or [])],
        "act_reached": max([n["act"] for n in nodes], default=0),
        "run_time_sec": safe_int(raw.get("run_time"), 0),
        "run_time_min": round(safe_num(raw.get("run_time"), 0) / 60.0, 1),
        "sec_per_floor": round(safe_num(raw.get("run_time"), 0) / floors, 1) if floors else None,
        "death": death,
        "death_display": display_id(death) if death else "—",
        "death_act": death_node["act"] if death_node else None,
        "death_floor": death_node["floor"] if death_node else None,
        "death_room": death_node["room"] if death_node else None,
        "party": party,
        "player_count": len(player_summaries),
        "players": player_summaries,
        "final_potions": final_potions,
        "final_relics": final_relics,
        "final_badges": final_badges,
        "final_cards": final_cards_flat,
        "final_potion_count": len(final_potions),
        "final_relic_count": len(final_relics),
        "deck_sizes": [p["deck_size"] for p in player_summaries],
        "deck_size_total": sum(p["deck_size"] for p in player_summaries),
        "starter_count_total": sum(p["starter_count"] for p in player_summaries),
        "curse_count_total": sum(p["curse_count"] for p in player_summaries),
        "upgraded_count_total": sum(p["upgraded_count"] for p in player_summaries),
        "enchanted_count_total": sum(p["enchanted_count"] for p in player_summaries),
        "map_counts": dict(path_counts),
        "act_counts": {str(k): dict(v) for k, v in act_counts.items()},
        "path_sequence": path_sequence,
        "first_elite": first_elite,
        "nodes": nodes,
        "timeline_events": timeline_events,
        "ancient_records": ancient_records,
        "event_records": event_records,
        "potion_records": potion_records,
        "shop_records": shop_records,
        "rest_records": rest_records,
        "relic_choice_records": relic_choice_records,
        "card_choice_records": card_choice_records,
        "mutation_records": mutation_records,
        "elite_records": elite_records,
        "totals": {k: int(v) if float(v).is_integer() else round(v, 3) for k, v in totals.items()},
    }
    return run


def count_records(records: Iterable[Dict[str, Any]], key: str = "id", picked_only: bool = False) -> List[Dict[str, Any]]:
    groups: Dict[str, Dict[str, Any]] = {}
    for rec in records:
        if picked_only and not rec.get("picked"):
            continue
        rid = rec.get(key) or "—"
        g = groups.setdefault(rid, {"id": rid, "display": rec.get("display") or display_id(rid), "count": 0, "wins": 0, "losses": 0, "abandons": 0, "floors": []})
        g["count"] += 1
        outcome = rec.get("outcome")
        if outcome == "win":
            g["wins"] += 1
        elif outcome == "loss":
            g["losses"] += 1
        elif outcome == "abandon":
            g["abandons"] += 1
        if rec.get("floor") is not None:
            g["floors"].append(rec["floor"])
    out = []
    for g in groups.values():
        g["win_rate_ex_abandon"] = round(pct(g["wins"], g["wins"] + g["losses"]), 1)
        g["avg_floor"] = round(mean(g.pop("floors")), 1)
        out.append(g)
    out.sort(key=lambda r: (-r["count"], r["display"]))
    return out


def summarize_runs(runs: List[Dict[str, Any]], source_roots: List[Path]) -> Dict[str, Any]:
    n = len(runs)
    wins = [r for r in runs if r["outcome"] == "win"]
    losses = [r for r in runs if r["outcome"] == "loss"]
    abandons = [r for r in runs if r["outcome"] == "abandon"]
    dates = [r["date"] for r in runs if r.get("date") and r["date"] != "unknown"]

    def subset_metrics(name: str, subset: List[Dict[str, Any]]) -> Dict[str, Any]:
        return {
            "subset": name,
            "n": len(subset),
            "avg_floor": round(mean(r["floors"] for r in subset), 1),
            "win_rate": round(pct(sum(1 for r in subset if r["outcome"] == "win"), len([r for r in subset if r["outcome"] != "abandon"])), 1),
            "potions_per_floor": round(mean((r["totals"].get("potion_used", 0) / r["floors"]) for r in subset if r["floors"]), 3),
            "final_potions_avg": round(mean(r["final_potion_count"] for r in subset), 2),
            "gold_per_floor": round(mean((r["totals"].get("gold_spent", 0) / r["floors"]) for r in subset if r["floors"]), 2),
            "removals_per_player": round(mean((r["totals"].get("cards_removed", 0) / max(1, r["player_count"])) for r in subset), 2),
            "starter_per_player": round(mean((r["starter_count_total"] / max(1, r["player_count"])) for r in subset), 2),
            "deck_per_player": round(mean((r["deck_size_total"] / max(1, r["player_count"])) for r in subset), 1),
            "card_pick_rate": round(mean(pct(r["totals"].get("card_picks", 0), r["totals"].get("card_rewards", 0)) for r in subset if r["totals"].get("card_rewards", 0)), 1),
            "elite_avg": round(mean(r["map_counts"].get("elite", 0) for r in subset), 2),
            "shop_avg": round(mean(r["map_counts"].get("shop", 0) for r in subset), 2),
            "campfire_tax_rate": round(pct(sum(1 for r in subset for rest in r["rest_records"] if rest.get("campfire_tax")), sum(len(r["rest_records"]) for r in subset)), 1),
        }

    all_event_records = [rec for r in runs for rec in r["event_records"]]
    all_ancient_records = [rec for r in runs for rec in r["ancient_records"]]
    all_potion_records = [rec for r in runs for rec in r["potion_records"]]
    all_relic_records = [rec for r in runs for rec in r["relic_choice_records"]]
    all_card_records = [rec for r in runs for rec in r["card_choice_records"]]
    all_mutations = [rec for r in runs for rec in r["mutation_records"]]
    all_shops = [rec for r in runs for rec in r["shop_records"]]
    all_rests = [rec for r in runs for rec in r["rest_records"]]
    all_elites = [rec for r in runs for rec in r["elite_records"]]

    death_records: List[Dict[str, Any]] = []
    for r in losses:
        death_records.append({
            "run_id": r["id"],
            "date": r["date"],
            "ascension": r["ascension"],
            "party": r["party"],
            "death": r["death"],
            "death_display": r["death_display"],
            "act": r["death_act"],
            "floor": r["death_floor"],
            "room": r["death_room"],
            "final_potions": r["final_potions"],
            "final_potion_count": r["final_potion_count"],
            "potions_used": r["totals"].get("potion_used", 0),
            "gold_spent": r["totals"].get("gold_spent", 0),
            "final_gold": (r["nodes"][-1]["summary"]["current_gold"] if r["nodes"] else None),
            "deck_sizes": r["deck_sizes"],
        })

    final_card_records = []
    final_relic_records = []
    final_badge_records = []
    final_potion_records = []
    for r in runs:
        for card in r["final_cards"]:
            final_card_records.append({"id": card.get("id"), "display": card.get("display"), "outcome": r["outcome"], "floor": card.get("floor"), "character": card.get("character")})
        for relic in r["final_relics"]:
            final_relic_records.append({"id": relic, "display": display_id(relic), "outcome": r["outcome"], "floor": r["floors"]})
        for badge in r["final_badges"]:
            final_badge_records.append({"id": badge, "display": display_id(badge), "outcome": r["outcome"], "floor": r["floors"]})
        for potion in r["final_potions"]:
            final_potion_records.append({"id": potion, "display": display_id(potion), "outcome": r["outcome"], "floor": r["floors"]})

    path_summary = []
    for r in runs:
        first = r.get("first_elite") or {}
        path_summary.append({
            "run_id": r["id"], "date": r["date"], "outcome": r["outcome"], "ascension": r["ascension"],
            "party": r["party"], "floors": r["floors"], "act_reached": r["act_reached"],
            "monsters": r["map_counts"].get("monster", 0), "elites": r["map_counts"].get("elite", 0),
            "shops": r["map_counts"].get("shop", 0), "rests": r["map_counts"].get("rest_site", 0),
            "unknowns": r["map_counts"].get("unknown", 0), "treasures": r["map_counts"].get("treasure", 0),
            "first_elite_floor": first.get("floor"), "fights_before_first_elite": first.get("fights_before"),
            "rests_before_first_elite": first.get("rests_before"), "shops_before_first_elite": first.get("shops_before"),
            "first_elite_entry_hp_pct": round(first.get("entry_hp_pct") * 100, 1) if first.get("entry_hp_pct") is not None else None,
            "path": " › ".join(r["path_sequence"][:24]) + (" …" if len(r["path_sequence"]) > 24 else ""),
        })

    shop_summary = {
        "visits": len(all_shops),
        "avg_entry_gold": round(mean(s["entry_gold"] for s in all_shops if s.get("entry_gold") is not None), 1),
        "avg_spent": round(mean(s["spent"] for s in all_shops), 1),
        "high_gold_low_spend": sum(1 for s in all_shops if s.get("high_gold_low_spend")),
        "total_bought_relics": sum(len(s.get("bought_relics", [])) for s in all_shops),
        "total_bought_potions": sum(len(s.get("bought_potions", [])) for s in all_shops),
        "total_bought_colorless": sum(len(s.get("bought_colorless", [])) for s in all_shops),
        "total_shop_removals": sum(len(s.get("cards_removed", [])) for s in all_shops),
    }
    rest_summary = {
        "visits": len(all_rests),
        "campfire_tax": sum(1 for s in all_rests if s.get("campfire_tax")),
        "campfire_tax_rate": round(pct(sum(1 for s in all_rests if s.get("campfire_tax")), len(all_rests)), 1),
        "avg_hp_healed": round(mean(s.get("hp_healed", 0) for s in all_rests), 1),
        "upgrade_sites": sum(1 for s in all_rests if s.get("upgraded_cards")),
    }

    death_counter = collections.Counter(r["death"] or "unknown" for r in losses)
    party_counter = collections.Counter(r["party"] for r in runs)
    asc_counter = collections.Counter(str(r["ascension"]) for r in runs)
    outcome_counter = collections.Counter(r["outcome"] for r in runs)

    hypotheses = []
    if losses:
        held_losses = sum(1 for r in losses if r["final_potion_count"] > 0)
        hypotheses.append(f"Potion timing leak: {held_losses}/{len(losses)} non-abandon losses ended with at least one potion held.")
        wm = subset_metrics("wins", wins)
        lm = subset_metrics("losses", losses)
        hypotheses.append(f"Winning runs used {wm['potions_per_floor']:.3f} potions/floor vs {lm['potions_per_floor']:.3f} in losses.")
        hypotheses.append(f"Shop conversion gap: wins spent {wm['gold_per_floor']:.2f} gold/floor vs {lm['gold_per_floor']:.2f} in losses.")
        hypotheses.append(f"Removal gap: wins removed {wm['removals_per_player']:.2f} cards/player vs {lm['removals_per_player']:.2f} in losses.")
        hypotheses.append(f"Starter residue: losses ended with {lm['starter_per_player']:.2f} Strike/Defend-like cards/player vs {wm['starter_per_player']:.2f} in wins.")
        if death_counter:
            death, count = death_counter.most_common(1)[0]
            hypotheses.append(f"Largest repeated death cluster: {display_id(death)} ({count} losses).")

    summary = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "source_roots": [str(p) for p in source_roots],
        "run_count": n,
        "date_range": [min(dates) if dates else None, max(dates) if dates else None],
        "games": dict(collections.Counter(r["game"] for r in runs)),
        "builds": dict(collections.Counter(str(r.get("build_id")) for r in runs)),
        "schema_versions": dict(collections.Counter(str(r.get("schema_version")) for r in runs)),
        "outcomes": dict(outcome_counter),
        "win_rate_overall": round(pct(len(wins), n), 1),
        "win_rate_ex_abandon": round(pct(len(wins), len(wins) + len(losses)), 1),
        "ascensions": dict(asc_counter),
        "act_depth": dict(collections.Counter(str(r["act_reached"]) for r in runs)),
        "parties": [{"party": k, "count": v} for k, v in party_counter.most_common()],
        "deaths": [{"id": k, "display": display_id(k), "count": v} for k, v in death_counter.most_common()],
        "metrics": [subset_metrics("all", runs), subset_metrics("wins", wins), subset_metrics("losses", losses), subset_metrics("abandons", abandons)],
        "shop_summary": shop_summary,
        "rest_summary": rest_summary,
        "hypotheses": hypotheses,
        "top_events": count_records(all_event_records)[:80],
        "top_ancient_offered": count_records(all_ancient_records)[:80],
        "top_ancient_chosen": count_records(all_ancient_records, picked_only=True)[:80],
        "top_potions": count_records(all_potion_records)[:120],
        "top_potions_used": count_records([r for r in all_potion_records if r.get("kind") == "potion_used"])[:80],
        "top_potions_final": count_records(final_potion_records)[:80],
        "top_relic_choices": count_records(all_relic_records)[:80],
        "top_relic_picks": count_records(all_relic_records, picked_only=True)[:80],
        "top_final_relics": count_records(final_relic_records)[:80],
        "top_final_cards": count_records(final_card_records)[:120],
        "top_badges": count_records(final_badge_records)[:80],
        "top_card_picks": count_records(all_card_records, picked_only=True)[:120],
        "mutation_summary": count_records(all_mutations, key="kind")[:80],
    }

    tables = {
        "death_records": death_records,
        "potion_missed_saves": [d for d in death_records if d["final_potion_count"] > 0],
        "shop_records": all_shops,
        "rest_records": all_rests,
        "event_records": all_event_records,
        "ancient_records": all_ancient_records,
        "relic_choice_records": all_relic_records,
        "potion_records": all_potion_records,
        "card_choice_records": all_card_records,
        "mutation_records": all_mutations,
        "elite_records": all_elites,
        "path_summary": path_summary,
    }
    return {"summary": summary, "tables": tables}


HTML_TEMPLATE = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Slay the Spire Save Forensics</title>
<style>
:root {
  --bg: #100d12;
  --bg-2: #17131b;
  --panel: #201923;
  --panel-2: #281f2c;
  --ink: #f4efe4;
  --muted: #b8aebf;
  --dim: #817686;
  --line: #3a3040;
  --accent: #f6b352;
  --accent-2: #d86f45;
  --good: #73d18a;
  --bad: #f2767a;
  --warn: #ffd166;
  --blue: #74b9ff;
  --purple: #b392f0;
  --shadow: rgba(0, 0, 0, .35);
  --radius: 18px;
  --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
  --sans: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  background:
    radial-gradient(900px 480px at 16% -8%, rgba(216, 111, 69, .18), transparent 60%),
    radial-gradient(760px 500px at 85% 0%, rgba(116, 185, 255, .11), transparent 58%),
    linear-gradient(180deg, #0f0b10, var(--bg) 42%, #0c0a0d);
  color: var(--ink);
  font-family: var(--sans);
  line-height: 1.45;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
header.hero {
  padding: 48px clamp(18px, 4vw, 64px) 24px;
  border-bottom: 1px solid rgba(246, 179, 82, .12);
}
.eyebrow { color: var(--accent); font: 700 12px/1 var(--mono); letter-spacing: .14em; text-transform: uppercase; }
h1 { margin: 12px 0 12px; max-width: 980px; font-size: clamp(38px, 7vw, 86px); line-height: .88; letter-spacing: -.06em; }
.hero p { max-width: 860px; color: var(--muted); font-size: clamp(16px, 2vw, 20px); }
.receipt { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 22px; }
.pill { border: 1px solid var(--line); border-radius: 999px; padding: 8px 12px; color: var(--muted); background: rgba(32,25,35,.7); font: 600 12px/1 var(--mono); }
nav {
  position: sticky; top: 0; z-index: 20; display: flex; gap: 8px; overflow-x: auto;
  padding: 10px clamp(18px, 4vw, 64px); background: rgba(15, 11, 16, .86); backdrop-filter: blur(14px);
  border-bottom: 1px solid rgba(255,255,255,.06);
}
nav a { flex: 0 0 auto; color: var(--muted); font-size: 13px; padding: 8px 10px; border-radius: 999px; border: 1px solid transparent; }
nav a:hover { color: var(--ink); border-color: var(--line); text-decoration: none; background: rgba(255,255,255,.04); }
main { padding: 24px clamp(18px, 4vw, 64px) 80px; }
section { margin: 36px 0 52px; scroll-margin-top: 72px; }
.section-title { display: flex; align-items: baseline; justify-content: space-between; gap: 20px; margin-bottom: 16px; }
h2 { margin: 0; font-size: clamp(24px, 3vw, 38px); letter-spacing: -.03em; }
.section-note { color: var(--muted); max-width: 820px; margin: 0 0 18px; }
.grid { display: grid; gap: 16px; }
.grid.kpi { grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); }
.grid.two { grid-template-columns: repeat(auto-fit, minmax(min(520px, 100%), 1fr)); }
.grid.three { grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); }
.card {
  background: linear-gradient(180deg, rgba(40,31,44,.92), rgba(27,22,31,.94));
  border: 1px solid rgba(255,255,255,.075);
  border-radius: var(--radius);
  box-shadow: 0 18px 50px var(--shadow);
  padding: 18px;
  min-width: 0;
}
.card h3 { margin: 0 0 10px; font-size: 16px; letter-spacing: -.01em; }
.kpi-card .value { font-size: clamp(28px, 4vw, 46px); line-height: 1; font-weight: 800; letter-spacing: -.05em; }
.kpi-card .label { color: var(--muted); margin-top: 8px; font-size: 13px; }
.kpi-card .sub { color: var(--dim); margin-top: 7px; font: 600 11px var(--mono); }
.controls { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 16px; }
label.control { display: grid; gap: 5px; color: var(--dim); font: 700 11px var(--mono); text-transform: uppercase; letter-spacing: .08em; }
select, input[type="search"] {
  appearance: none; border: 1px solid var(--line); background: #17121a; color: var(--ink);
  border-radius: 12px; padding: 10px 12px; min-width: 150px; font: 500 14px var(--sans);
}
input[type="search"] { min-width: min(420px, 90vw); }
button {
  border: 1px solid var(--line); color: var(--ink); background: #1c1620; border-radius: 12px; padding: 10px 12px;
  cursor: pointer; font-weight: 700;
}
button:hover, button:focus { border-color: var(--accent); outline: none; }
.table-wrap { overflow: auto; border: 1px solid rgba(255,255,255,.06); border-radius: 14px; background: rgba(0,0,0,.14); }
table { width: 100%; border-collapse: collapse; min-width: 720px; }
th, td { padding: 9px 10px; border-bottom: 1px solid rgba(255,255,255,.06); text-align: left; vertical-align: top; font-size: 13px; }
th { position: sticky; top: 0; z-index: 1; background: #211926; color: var(--muted); font: 800 11px/1.2 var(--mono); text-transform: uppercase; letter-spacing: .08em; }
tr:hover td { background: rgba(255,255,255,.025); }
.num { font-variant-numeric: tabular-nums; font-family: var(--mono); }
.badge { display: inline-flex; align-items: center; gap: 5px; border-radius: 999px; padding: 3px 8px; font: 800 11px/1.4 var(--mono); border: 1px solid var(--line); color: var(--muted); margin: 1px 3px 1px 0; white-space: nowrap; }
.badge.win { color: #b9f5c6; border-color: rgba(115, 209, 138, .35); background: rgba(115,209,138,.1); }
.badge.loss { color: #ffc6c8; border-color: rgba(242,118,122,.38); background: rgba(242,118,122,.1); }
.badge.abandon { color: #ffe8a6; border-color: rgba(255,209,102,.35); background: rgba(255,209,102,.09); }
.bar-list { display: grid; gap: 9px; }
.bar-row { display: grid; grid-template-columns: minmax(120px, 1fr) minmax(130px, 2fr) 54px; gap: 10px; align-items: center; color: var(--muted); font-size: 13px; }
.bar-track { height: 9px; background: #120f14; border-radius: 999px; overflow: hidden; box-shadow: inset 0 0 0 1px rgba(255,255,255,.05); }
.bar-fill { height: 100%; width: 0; background: linear-gradient(90deg, var(--accent), var(--accent-2)); border-radius: inherit; }
.chart { width: 100%; min-height: 320px; border-radius: 16px; background: linear-gradient(180deg, rgba(255,255,255,.035), rgba(255,255,255,.012)); border: 1px solid rgba(255,255,255,.06); overflow: hidden; }
.chart svg { display: block; width: 100%; height: auto; }
.legend { display: flex; gap: 12px; flex-wrap: wrap; color: var(--muted); font-size: 12px; margin-top: 8px; }
.swatch { display: inline-block; width: 10px; height: 10px; border-radius: 99px; margin-right: 5px; }
.hypotheses { margin: 0; padding-left: 20px; color: var(--muted); }
.hypotheses li { margin: 7px 0; }
.path-strip { display: flex; gap: 3px; flex-wrap: wrap; align-items: center; }
.room-dot { width: 16px; height: 16px; border-radius: 5px; border: 1px solid rgba(255,255,255,.18); display: inline-block; }
.room-monster { background: #87584a; }
.room-elite { background: #d86f45; }
.room-boss { background: #f2767a; }
.room-shop { background: #f6b352; }
.room-rest_site { background: #73d18a; }
.room-treasure { background: #ffd166; }
.room-unknown { background: #b392f0; }
.room-ancient { background: #74b9ff; }
.small { color: var(--dim); font-size: 12px; }
.split-detail { display: grid; grid-template-columns: minmax(280px, .8fr) minmax(420px, 1.2fr); gap: 16px; }
pre.code { white-space: pre-wrap; background: #0c090d; border: 1px solid var(--line); border-radius: 14px; padding: 12px; color: var(--muted); font-size: 12px; max-height: 320px; overflow: auto; }
footer { color: var(--dim); border-top: 1px solid rgba(255,255,255,.06); padding: 28px clamp(18px, 4vw, 64px); }
@media (max-width: 880px) { .split-detail { grid-template-columns: 1fr; } h1 { letter-spacing: -.045em; } }
@media (prefers-reduced-motion: reduce) { html { scroll-behavior: auto; } * { transition: none !important; animation: none !important; } }
@media print { nav, .controls, button { display: none !important; } body { background: #fff; color: #111; } .card { box-shadow: none; break-inside: avoid; } }
</style>
</head>
<body>
<header class="hero">
  <div class="eyebrow">Local save forensics · STS run-history</div>
  <h1>Slay the Spire Save Forensics</h1>
  <p>A proof-bearing dashboard generated from local <code>.run</code> files: resource curves, pathing, event choices, ancient starts, potion missed-saves, shops, rests, transformations, enchantments, relics, decks, badges, and raw run drilldowns.</p>
  <div class="receipt" id="receipt"></div>
</header>
<nav>
  <a href="#overview">Overview</a><a href="#timeline">Timeline</a><a href="#deaths">Deaths & Potions</a><a href="#shops">Shops & Rests</a><a href="#events">Events & Ancient</a><a href="#deck">Deck / Relics</a><a href="#pathing">Pathing</a><a href="#ledger">Run Ledger</a>
</nav>
<main>
  <section id="overview">
    <div class="section-title"><h2>Overview</h2><span class="small">Filters apply to run-level views; evidence tables remain complete.</span></div>
    <div class="controls" id="controls"></div>
    <div class="grid kpi" id="kpis"></div>
    <div class="grid two" style="margin-top:16px">
      <div class="card"><h3>Normalized comparison</h3><div class="table-wrap"><table id="metricsTable"></table></div></div>
      <div class="card"><h3>Current coaching hypotheses</h3><ol class="hypotheses" id="hypotheses"></ol></div>
    </div>
    <div class="grid three" style="margin-top:16px">
      <div class="card"><h3>Outcomes</h3><div id="outcomeBars" class="bar-list"></div></div>
      <div class="card"><h3>Death clusters</h3><div id="deathBars" class="bar-list"></div></div>
      <div class="card"><h3>Parties</h3><div id="partyBars" class="bar-list"></div></div>
    </div>
  </section>

  <section id="timeline">
    <div class="section-title"><h2>Run timeline explorer</h2></div>
    <p class="section-note">Pick a run to inspect floor-by-floor HP, gold, damage, room sequence, choices, purchases, removals, upgrades, transforms, and potions. This is the useful uncomfortable part.</p>
    <div class="controls"><label class="control">Selected run<select id="runSelect"></select></label><button id="latestLossBtn">Latest loss</button><button id="latestWinBtn">Latest win</button></div>
    <div class="grid two">
      <div class="card"><h3>Resource curve</h3><div id="resourceChart" class="chart"></div><div class="legend"><span><i class="swatch" style="background:var(--good)"></i>HP %</span><span><i class="swatch" style="background:var(--accent)"></i>Gold</span><span><i class="swatch" style="background:var(--bad)"></i>Damage bars</span></div></div>
      <div class="card"><h3>Run detail</h3><div id="runDetail"></div></div>
    </div>
    <div class="card" style="margin-top:16px"><h3>Floor ledger</h3><div class="table-wrap"><table id="nodeTable"></table></div></div>
  </section>

  <section id="deaths">
    <div class="section-title"><h2>Deaths & potion missed-saves</h2></div>
    <div class="grid two">
      <div class="card"><h3>Deaths with potions held</h3><div class="table-wrap"><table id="missedPotionTable"></table></div></div>
      <div class="card"><h3>Potion economy</h3><div class="grid two"><div><h3>Used</h3><div id="potionsUsedBars" class="bar-list"></div></div><div><h3>Final held</h3><div id="potionsFinalBars" class="bar-list"></div></div></div></div>
    </div>
    <div class="card" style="margin-top:16px"><h3>All death records</h3><div class="table-wrap"><table id="deathTable"></table></div></div>
  </section>

  <section id="shops">
    <div class="section-title"><h2>Shops & rest sites</h2></div>
    <div class="grid kpi" id="shopRestKpis"></div>
    <div class="grid two" style="margin-top:16px">
      <div class="card"><h3>Shop ledger</h3><div class="table-wrap"><table id="shopTable"></table></div></div>
      <div class="card"><h3>Rest-site ledger</h3><div class="table-wrap"><table id="restTable"></table></div></div>
    </div>
  </section>

  <section id="events">
    <div class="section-title"><h2>Events & Ancient starts</h2></div>
    <div class="grid two">
      <div class="card"><h3>Most common event choices</h3><div id="eventBars" class="bar-list"></div></div>
      <div class="card"><h3>Ancient choices picked</h3><div id="ancientBars" class="bar-list"></div></div>
    </div>
    <div class="grid two" style="margin-top:16px">
      <div class="card"><h3>Event ledger</h3><div class="table-wrap"><table id="eventTable"></table></div></div>
      <div class="card"><h3>Ancient offer ledger</h3><div class="table-wrap"><table id="ancientTable"></table></div></div>
    </div>
  </section>

  <section id="deck">
    <div class="section-title"><h2>Decks, relics, badges, mutations</h2></div>
    <div class="grid three">
      <div class="card"><h3>Top final cards</h3><div id="cardBars" class="bar-list"></div></div>
      <div class="card"><h3>Top final relics</h3><div id="relicBars" class="bar-list"></div></div>
      <div class="card"><h3>Badges</h3><div id="badgeBars" class="bar-list"></div></div>
    </div>
    <div class="grid two" style="margin-top:16px">
      <div class="card"><h3>Mutation ledger</h3><div class="table-wrap"><table id="mutationTable"></table></div></div>
      <div class="card"><h3>Relic choices</h3><div class="table-wrap"><table id="relicChoiceTable"></table></div></div>
    </div>
  </section>

  <section id="pathing">
    <div class="section-title"><h2>Pathing</h2></div>
    <div class="grid two">
      <div class="card"><h3>Path summary</h3><div class="table-wrap"><table id="pathTable"></table></div></div>
      <div class="card"><h3>Elite ledger</h3><div class="table-wrap"><table id="eliteTable"></table></div></div>
    </div>
  </section>

  <section id="ledger">
    <div class="section-title"><h2>Raw run ledger</h2></div>
    <div class="card"><div class="table-wrap"><table id="runTable"></table></div></div>
  </section>
</main>
<footer>
  Generated locally from run-history files. No game saves were modified. If this dashboard seems severe, blame the evidence; it has poor bedside manner.
</footer>
<script id="payload" type="application/json">__DATA__</script>
<script>
const DATA = JSON.parse(document.getElementById('payload').textContent);
const S = { outcome: 'all', ascension: 'all', party: 'all', search: '', selectedRunId: null };
const $ = (s) => document.querySelector(s);
const fmt = (v, digits=0) => v === null || v === undefined || Number.isNaN(v) ? '—' : (typeof v === 'number' ? v.toLocaleString(undefined, {maximumFractionDigits: digits}) : String(v));
const pct = (v) => v === null || v === undefined ? '—' : `${fmt(v, 1)}%`;
const badge = (outcome) => `<span class="badge ${outcome}">${outcome}</span>`;
const roomClass = (room) => `room-${String(room || 'unknown').replace(/[^a-z0-9_-]/gi,'_')}`;
function esc(v) { return String(v ?? '—').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])); }
function listBadges(xs, limit=6) { if (!xs || !xs.length) return '<span class="small">—</span>'; const more = xs.length > limit ? `<span class="small">+${xs.length-limit}</span>` : ''; return xs.slice(0,limit).map(x => `<span class="badge">${esc(display(x))}</span>`).join('') + more; }
function display(id) { return String(id ?? '—').replace(/\.title$/,'').replace(/_/g,' ').replace(/\./g,' · ').toLowerCase().replace(/\b\w/g, m => m.toUpperCase()); }
function runById(id) { return DATA.runs.find(r => r.id === id) || DATA.runs[DATA.runs.length - 1]; }
function filteredRuns() {
  return DATA.runs.filter(r =>
    (S.outcome === 'all' || r.outcome === S.outcome) &&
    (S.ascension === 'all' || String(r.ascension) === S.ascension) &&
    (S.party === 'all' || r.party === S.party) &&
    (!S.search || [r.id, r.date, r.party, r.death_display, r.seed].join(' ').toLowerCase().includes(S.search.toLowerCase()))
  );
}
function countBy(rows, fn) { const m = new Map(); rows.forEach(r => { const k = fn(r) ?? '—'; m.set(k, (m.get(k)||0)+1); }); return [...m.entries()].sort((a,b)=>b[1]-a[1]); }
function mean(rows, fn) { const vals = rows.map(fn).filter(v => typeof v === 'number' && !Number.isNaN(v)); return vals.length ? vals.reduce((a,b)=>a+b,0)/vals.length : null; }
function renderBars(el, rows, labelKey='display', valueKey='count', limit=12) {
  const target = typeof el === 'string' ? $(el) : el;
  const data = rows.slice(0, limit);
  const max = Math.max(1, ...data.map(r => typeof r === 'object' ? r[valueKey] : r[1]));
  target.innerHTML = data.map(r => {
    const label = typeof r === 'object' ? (r[labelKey] ?? r.id ?? r.party) : r[0];
    const value = typeof r === 'object' ? r[valueKey] : r[1];
    return `<div class="bar-row"><span title="${esc(label)}">${esc(label)}</span><div class="bar-track"><div class="bar-fill" style="width:${Math.max(2, value / max * 100)}%"></div></div><b class="num">${fmt(value)}</b></div>`;
  }).join('') || '<div class="small">No records.</div>';
}
function renderTable(el, rows, cols, limit=120) {
  const target = typeof el === 'string' ? $(el) : el;
  const visible = rows.slice(0, limit);
  target.innerHTML = `<thead><tr>${cols.map(c=>`<th>${esc(c.label)}</th>`).join('')}</tr></thead><tbody>` +
    visible.map(row => `<tr>${cols.map(c => {
      let v = typeof c.value === 'function' ? c.value(row) : row[c.key];
      if (Array.isArray(v)) v = listBadges(v, c.limit || 5);
      else if (c.html) v = v;
      else v = esc(v);
      return `<td class="${c.num ? 'num' : ''}">${v}</td>`;
    }).join('')}</tr>`).join('') + `</tbody>`;
}
function roomDots(seq) { return `<div class="path-strip">${seq.map(r => `<span class="room-dot ${roomClass(r)}" title="${esc(r)}"></span>`).join('')}</div>`; }
function initControls() {
  const asc = [...new Set(DATA.runs.map(r => String(r.ascension)))].sort((a,b)=>Number(a)-Number(b));
  const parties = [...new Set(DATA.runs.map(r => r.party))].sort();
  $('#controls').innerHTML = `
    <label class="control">Outcome<select id="outcomeFilter"><option value="all">All</option><option value="win">Wins</option><option value="loss">Losses</option><option value="abandon">Abandons</option></select></label>
    <label class="control">Ascension<select id="ascFilter"><option value="all">All</option>${asc.map(a=>`<option value="${esc(a)}">A${esc(a)}</option>`).join('')}</select></label>
    <label class="control">Party<select id="partyFilter"><option value="all">All</option>${parties.map(p=>`<option value="${esc(p)}">${esc(p)}</option>`).join('')}</select></label>
    <label class="control">Search<input id="searchFilter" type="search" placeholder="run, seed, party, death…"></label>`;
  $('#outcomeFilter').addEventListener('change', e => { S.outcome = e.target.value; renderAll(); });
  $('#ascFilter').addEventListener('change', e => { S.ascension = e.target.value; renderAll(); });
  $('#partyFilter').addEventListener('change', e => { S.party = e.target.value; renderAll(); });
  $('#searchFilter').addEventListener('input', e => { S.search = e.target.value; renderAll(); });
  const select = $('#runSelect');
  select.innerHTML = DATA.runs.slice().reverse().map(r => `<option value="${esc(r.id)}">${esc(r.date)} · ${r.outcome.toUpperCase()} · A${esc(r.ascension)} · ${esc(r.party)} · F${r.floors}</option>`).join('');
  select.addEventListener('change', e => { S.selectedRunId = e.target.value; renderSelectedRun(); });
  $('#latestLossBtn').addEventListener('click', () => { const r = DATA.runs.slice().reverse().find(r=>r.outcome==='loss'); if (r) { S.selectedRunId = r.id; select.value = r.id; renderSelectedRun(); }});
  $('#latestWinBtn').addEventListener('click', () => { const r = DATA.runs.slice().reverse().find(r=>r.outcome==='win'); if (r) { S.selectedRunId = r.id; select.value = r.id; renderSelectedRun(); }});
  S.selectedRunId = DATA.runs[DATA.runs.length - 1]?.id;
  if (S.selectedRunId) select.value = S.selectedRunId;
}
function renderReceipt() {
  const s = DATA.summary;
  $('#receipt').innerHTML = [
    `Generated ${s.generated_at}`,
    `${s.run_count} runs`,
    `${s.date_range[0]} → ${s.date_range[1]}`,
    `Win rate ${s.win_rate_ex_abandon}% ex-abandon`,
    `<a href="data.json">data.json</a>`,
  ].map(x => `<span class="pill">${x}</span>`).join('');
}
function renderOverview() {
  const runs = filteredRuns();
  const wins = runs.filter(r=>r.outcome==='win').length, losses = runs.filter(r=>r.outcome==='loss').length, abandons = runs.filter(r=>r.outcome==='abandon').length;
  const nonAbandon = wins + losses;
  $('#kpis').innerHTML = [
    ['Runs', runs.length, `${DATA.summary.run_count} total parsed`],
    ['Win rate', nonAbandon ? `${fmt(wins/nonAbandon*100,1)}%` : '—', 'excluding abandons'],
    ['Avg floor', fmt(mean(runs, r=>r.floors),1), 'filtered runs'],
    ['Potion missed-saves', DATA.tables.potion_missed_saves.length, 'losses ending with potions'],
    ['Shop visits', DATA.summary.shop_summary.visits, `${DATA.summary.shop_summary.high_gold_low_spend} high-gold / low-spend`],
    ['Campfire tax', `${DATA.summary.rest_summary.campfire_tax_rate}%`, `${DATA.summary.rest_summary.campfire_tax}/${DATA.summary.rest_summary.visits} rest sites`],
  ].map(([label,value,sub]) => `<div class="card kpi-card"><div class="value">${value}</div><div class="label">${label}</div><div class="sub">${esc(sub)}</div></div>`).join('');
  renderTable('#metricsTable', DATA.summary.metrics, [
    {label:'Subset', key:'subset'}, {label:'n', key:'n', num:true}, {label:'Avg floor', key:'avg_floor', num:true},
    {label:'Potions/floor', key:'potions_per_floor', num:true}, {label:'Final potions', key:'final_potions_avg', num:true},
    {label:'Gold/floor', key:'gold_per_floor', num:true}, {label:'Removals/player', key:'removals_per_player', num:true},
    {label:'Starter/player', key:'starter_per_player', num:true}, {label:'Deck/player', key:'deck_per_player', num:true},
    {label:'Pick rate', value:r=>`${r.card_pick_rate}%`, num:true}, {label:'Elites', key:'elite_avg', num:true}, {label:'Campfire tax', value:r=>`${r.campfire_tax_rate}%`, num:true},
  ], 10);
  $('#hypotheses').innerHTML = DATA.summary.hypotheses.map(h => `<li>${esc(h)}</li>`).join('');
  renderBars('#outcomeBars', countBy(runs, r=>r.outcome).map(([k,v])=>({display:k,count:v})), 'display','count', 8);
  renderBars('#deathBars', DATA.summary.deaths, 'display','count', 10);
  renderBars('#partyBars', DATA.summary.parties, 'party','count', 10);
}
function renderResourceChart(run) {
  const nodes = run.nodes || [];
  if (!nodes.length) { $('#resourceChart').innerHTML = '<div class="small" style="padding:18px">No nodes.</div>'; return; }
  const W = 960, H = 320, L = 46, R = 24, T = 22, B = 42;
  const maxFloor = Math.max(...nodes.map(n=>n.floor), 1);
  const maxGold = Math.max(1, ...nodes.map(n=>n.summary.current_gold || 0));
  const maxDamage = Math.max(1, ...nodes.map(n=>n.summary.damage_taken || 0));
  const x = f => L + (f-1)/(Math.max(1,maxFloor-1))*(W-L-R);
  const yHp = p => T + (1-(p ?? 0))*(H-T-B);
  const yGold = g => T + (1-(g/maxGold))*(H-T-B);
  const hpPath = nodes.map((n,i)=>`${i?'L':'M'}${x(n.floor).toFixed(1)},${yHp(n.summary.hp_pct).toFixed(1)}`).join(' ');
  const goldPath = nodes.map((n,i)=>`${i?'L':'M'}${x(n.floor).toFixed(1)},${yGold(n.summary.current_gold).toFixed(1)}`).join(' ');
  const bars = nodes.map(n => { const h = (n.summary.damage_taken || 0)/maxDamage*56; return `<rect x="${x(n.floor)-3}" y="${H-B-h}" width="6" height="${h}" fill="rgba(242,118,122,.42)" rx="2"><title>F${n.floor}: ${n.summary.damage_taken} damage</title></rect>`; }).join('');
  const dots = nodes.map(n => `<circle cx="${x(n.floor)}" cy="${H-B+17}" r="5" class="${roomClass(n.room)}"><title>F${n.floor} · ${n.room_label}</title></circle>`).join('');
  const grid = [0,.25,.5,.75,1].map(p => `<line x1="${L}" x2="${W-R}" y1="${yHp(p)}" y2="${yHp(p)}" stroke="rgba(255,255,255,.06)"/><text x="10" y="${yHp(p)+4}" fill="#817686" font-size="11">${Math.round(p*100)}%</text>`).join('');
  $('#resourceChart').innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="resource chart">
    ${grid}<line x1="${L}" x2="${W-R}" y1="${H-B}" y2="${H-B}" stroke="rgba(255,255,255,.16)"/>
    ${bars}<path d="${goldPath}" fill="none" stroke="var(--accent)" stroke-width="3" opacity=".9"/><path d="${hpPath}" fill="none" stroke="var(--good)" stroke-width="4"/>
    ${nodes.map(n => `<circle cx="${x(n.floor)}" cy="${yHp(n.summary.hp_pct)}" r="3" fill="var(--good)"><title>F${n.floor}: HP ${fmt((n.summary.hp_pct||0)*100,1)}%, gold ${fmt(n.summary.current_gold)}, damage ${fmt(n.summary.damage_taken)}</title></circle>`).join('')}
    ${dots}<text x="${L}" y="${H-12}" fill="#817686" font-size="12">Floor</text><text x="${W-R-90}" y="${H-12}" fill="#817686" font-size="12">Gold max ${fmt(maxGold)}</text>
  </svg>`;
}
function renderSelectedRun() {
  const run = runById(S.selectedRunId);
  if (!run) return;
  $('#runSelect').value = run.id;
  renderResourceChart(run);
  const firstElite = run.first_elite ? `First elite F${run.first_elite.floor}, ${run.first_elite.fights_before} fights before, entry HP ${pct(run.first_elite.entry_hp_pct*100)}` : 'No Act 1 elite';
  $('#runDetail').innerHTML = `<div class="grid two">
    <div><span class="small">Result</span><div>${badge(run.outcome)} <span class="badge">A${esc(run.ascension)}</span> <span class="badge">F${run.floors}</span></div></div>
    <div><span class="small">Party</span><div>${esc(run.party)}</div></div>
    <div><span class="small">Death</span><div>${esc(run.death_display)}</div></div>
    <div><span class="small">Runtime</span><div class="num">${fmt(run.run_time_min,1)} min · ${fmt(run.sec_per_floor,1)} sec/floor</div></div>
    <div><span class="small">Decks</span><div>${run.deck_sizes.map(x=>`<span class="badge">${x}</span>`).join('')}</div></div>
    <div><span class="small">Final potions</span><div>${listBadges(run.final_potions)}</div></div>
  </div><p class="small" style="margin-top:14px">${esc(firstElite)}</p><div style="margin-top:8px">${roomDots(run.path_sequence)}</div>`;
  renderTable('#nodeTable', run.nodes, [
    {label:'F', key:'floor', num:true}, {label:'Act', key:'act', num:true}, {label:'Room', key:'room_label'},
    {label:'HP %', value:n=>pct((n.summary.hp_pct ?? 0)*100), num:true}, {label:'HP', value:n=>`${fmt(n.summary.current_hp)}/${fmt(n.summary.max_hp)}`, num:true},
    {label:'Damage', value:n=>fmt(n.summary.damage_taken), num:true}, {label:'Heal', value:n=>fmt(n.summary.hp_healed), num:true},
    {label:'Gold', value:n=>fmt(n.summary.current_gold), num:true}, {label:'Spent', value:n=>fmt(n.summary.gold_spent), num:true},
    {label:'Notable', value:n=>{
      const it=n.items||{}; const parts=[];
      ['potion_used','potion_discarded','bought_potions','bought_relics','cards_removed','upgraded_cards','card_picks','event_choices','ancient_choices'].forEach(k=>{ if(it[k]&&it[k].length) parts.push(`<span class="badge">${k.replace(/_/g,' ')}: ${it[k].slice(0,3).map(display).join(', ')}</span>`); });
      return parts.join('') || '<span class="small">—</span>';
    }, html:true},
  ], 80);
}
function renderEvidenceTables() {
  renderTable('#missedPotionTable', DATA.tables.potion_missed_saves, [
    {label:'Date', key:'date'}, {label:'Run', key:'run_id'}, {label:'A', key:'ascension', num:true}, {label:'Party', key:'party'}, {label:'Floor', key:'floor', num:true}, {label:'Death', key:'death_display'}, {label:'Held potions', key:'final_potions'}, {label:'Used', key:'potions_used', num:true}, {label:'Final gold', key:'final_gold', num:true}
  ], 80);
  renderTable('#deathTable', DATA.tables.death_records, [
    {label:'Date', key:'date'}, {label:'Run', key:'run_id'}, {label:'A', key:'ascension', num:true}, {label:'Party', key:'party'}, {label:'Act', key:'act', num:true}, {label:'Floor', key:'floor', num:true}, {label:'Room', key:'room'}, {label:'Death', key:'death_display'}, {label:'Potions held', key:'final_potion_count', num:true}, {label:'Final potions', key:'final_potions'}
  ], 120);
  renderTable('#shopTable', DATA.tables.shop_records, [
    {label:'Date', key:'date'}, {label:'Run', key:'run_id'}, {label:'Result', value:r=>badge(r.outcome), html:true}, {label:'A', key:'ascension', num:true}, {label:'Floor', key:'floor', num:true}, {label:'Entry gold', key:'entry_gold', num:true}, {label:'Spent', key:'spent', num:true}, {label:'After', key:'after_gold', num:true}, {label:'Relics', key:'bought_relics'}, {label:'Potions', key:'bought_potions'}, {label:'Colorless', key:'bought_colorless'}, {label:'Removed', key:'cards_removed'}, {label:'Flag', value:r=>r.high_gold_low_spend?'high gold / low spend':'', html:false}
  ], 160);
  renderTable('#restTable', DATA.tables.rest_records, [
    {label:'Date', key:'date'}, {label:'Run', key:'run_id'}, {label:'Result', value:r=>badge(r.outcome), html:true}, {label:'Floor', key:'floor', num:true}, {label:'Choices', key:'choices'}, {label:'Upgrades', key:'upgraded_cards'}, {label:'Healed', key:'hp_healed', num:true}, {label:'Prev dmg', key:'damage_previous_node', num:true}, {label:'Tax', value:r=>r.campfire_tax?'yes':'no'}
  ], 160);
  renderTable('#eventTable', DATA.tables.event_records, [
    {label:'Date', key:'date'}, {label:'Run', key:'run_id'}, {label:'Result', value:r=>badge(r.outcome), html:true}, {label:'F', key:'floor', num:true}, {label:'Player', key:'player'}, {label:'Event option', key:'display'}, {label:'Variables', key:'variables_text'}
  ], 180);
  renderTable('#ancientTable', DATA.tables.ancient_records, [
    {label:'Date', key:'date'}, {label:'Run', key:'run_id'}, {label:'Result', value:r=>badge(r.outcome), html:true}, {label:'F', key:'floor', num:true}, {label:'Player', key:'player'}, {label:'Option', key:'display'}, {label:'Picked', value:r=>r.picked?'yes':'no'}, {label:'Offered set', key:'offered'}
  ], 180);
  renderTable('#mutationTable', DATA.tables.mutation_records, [
    {label:'Date', key:'date'}, {label:'Run', key:'run_id'}, {label:'Result', value:r=>badge(r.outcome), html:true}, {label:'F', key:'floor', num:true}, {label:'Room', key:'room'}, {label:'Player', key:'player'}, {label:'Kind', key:'kind'}, {label:'Item', key:'display'}, {label:'Original', value:r=>r.original_display||''}, {label:'Enchantment', key:'enchantment_display'}
  ], 220);
  renderTable('#relicChoiceTable', DATA.tables.relic_choice_records, [
    {label:'Date', key:'date'}, {label:'Run', key:'run_id'}, {label:'Result', value:r=>badge(r.outcome), html:true}, {label:'F', key:'floor', num:true}, {label:'Player', key:'player'}, {label:'Relic', key:'display'}, {label:'Picked', value:r=>r.picked?'yes':'no'}, {label:'Offered', key:'offered'}
  ], 180);
  renderTable('#pathTable', DATA.tables.path_summary, [
    {label:'Date', key:'date'}, {label:'Run', key:'run_id'}, {label:'Result', value:r=>badge(r.outcome), html:true}, {label:'A', key:'ascension', num:true}, {label:'Party', key:'party'}, {label:'F', key:'floors', num:true}, {label:'Mon', key:'monsters', num:true}, {label:'Elite', key:'elites', num:true}, {label:'Shop', key:'shops', num:true}, {label:'Rest', key:'rests', num:true}, {label:'1st elite F', key:'first_elite_floor', num:true}, {label:'Fights before', key:'fights_before_first_elite', num:true}, {label:'HP before', value:r=>r.first_elite_entry_hp_pct==null?'—':`${r.first_elite_entry_hp_pct}%`, num:true}, {label:'Path', key:'path'}
  ], 140);
  renderTable('#eliteTable', DATA.tables.elite_records, [
    {label:'Date', key:'date'}, {label:'Run', key:'run_id'}, {label:'Result', value:r=>badge(r.outcome), html:true}, {label:'A', key:'ascension', num:true}, {label:'Act', key:'act', num:true}, {label:'F', key:'floor', num:true}, {label:'Entry HP', value:r=>r.entry_hp_pct==null?'—':`${fmt(r.entry_hp_pct*100,1)}%`, num:true}, {label:'Damage', key:'damage_taken', num:true}, {label:'Potions used', key:'potions_used'}, {label:'Cards', key:'cards_gained'}, {label:'Relics', key:'relics_picked'}
  ], 160);
  renderTable('#runTable', filteredRuns().slice().reverse(), [
    {label:'Date', key:'date'}, {label:'Run', key:'id'}, {label:'Result', value:r=>badge(r.outcome), html:true}, {label:'A', key:'ascension', num:true}, {label:'Floors', key:'floors', num:true}, {label:'Party', key:'party'}, {label:'Death', key:'death_display'}, {label:'Elites', value:r=>r.map_counts.elite||0, num:true}, {label:'Shops', value:r=>r.map_counts.shop||0, num:true}, {label:'Decks', value:r=>r.deck_sizes.join('/')}, {label:'Potions used/final', value:r=>`${r.totals.potion_used||0}/${r.final_potion_count}`, num:true}, {label:'Gold spent', value:r=>r.totals.gold_spent||0, num:true}, {label:'Seed', key:'seed'}
  ], 200);
}
function renderStaticBars() {
  renderBars('#potionsUsedBars', DATA.summary.top_potions_used, 'display', 'count', 12);
  renderBars('#potionsFinalBars', DATA.summary.top_potions_final, 'display', 'count', 12);
  renderBars('#eventBars', DATA.summary.top_events, 'display', 'count', 12);
  renderBars('#ancientBars', DATA.summary.top_ancient_chosen, 'display', 'count', 12);
  renderBars('#cardBars', DATA.summary.top_final_cards, 'display', 'count', 12);
  renderBars('#relicBars', DATA.summary.top_final_relics, 'display', 'count', 12);
  renderBars('#badgeBars', DATA.summary.top_badges, 'display', 'count', 12);
  $('#shopRestKpis').innerHTML = [
    ['Shop visits', DATA.summary.shop_summary.visits, `avg entry ${fmt(DATA.summary.shop_summary.avg_entry_gold,1)} · avg spend ${fmt(DATA.summary.shop_summary.avg_spent,1)}`],
    ['High gold / low spend', DATA.summary.shop_summary.high_gold_low_spend, 'entry ≥150, spent <75'],
    ['Shop removals', DATA.summary.shop_summary.total_shop_removals, 'cards removed at shops'],
    ['Bought potions', DATA.summary.shop_summary.total_bought_potions, 'shop potion purchases'],
    ['Rest sites', DATA.summary.rest_summary.visits, `${DATA.summary.rest_summary.upgrade_sites} with upgrades`],
    ['Campfire tax', `${DATA.summary.rest_summary.campfire_tax_rate}%`, `${DATA.summary.rest_summary.campfire_tax} rest sites healing/mending`],
  ].map(([label,value,sub]) => `<div class="card kpi-card"><div class="value">${value}</div><div class="label">${label}</div><div class="sub">${esc(sub)}</div></div>`).join('');
}
function renderAll() { renderOverview(); renderEvidenceTables(); }
initControls(); renderReceipt(); renderStaticBars(); renderAll(); renderSelectedRun();
</script>
</body>
</html>
'''


def build_payload(runs: List[Dict[str, Any]], source_roots: List[Path]) -> Dict[str, Any]:
    summarized = summarize_runs(runs, source_roots)
    return {
        "summary": summarized["summary"],
        "runs": runs,
        "tables": summarized["tables"],
    }


def write_site(payload: Dict[str, Any], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    data_json = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False)
    (out_dir / "data.json").write_text(data_json, encoding="utf-8")
    embedded = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
    # Keep JSON inert inside script tag even if future save strings contain HTML-ish text.
    embedded = embedded.replace("<", "\\u003c").replace("</", "<\\/")
    html_text = HTML_TEMPLATE.replace("__DATA__", embedded)
    (out_dir / "index.html").write_text(html_text, encoding="utf-8")
    manifest = {
        "generated_at": payload["summary"]["generated_at"],
        "run_count": payload["summary"]["run_count"],
        "outputs": ["index.html", "data.json"],
        "source_roots": payload["summary"]["source_roots"],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate STS save-forensics website")
    parser.add_argument("--path", action="append", help="Run-history directory or file. Can be passed multiple times.")
    parser.add_argument("--out", default="/Users/ericfode/.hermes/gateway-scratch/sts-save-forensics", help="Output directory")
    args = parser.parse_args()
    roots = [Path(p).expanduser() for p in args.path] if args.path else discover_roots()
    loaded = load_runs(roots)
    if not loaded:
        raise SystemExit(f"No run-history files found under: {', '.join(str(p) for p in roots)}")
    parsed = [parse_run(path, raw) for path, raw in loaded]
    payload = build_payload(parsed, roots)
    write_site(payload, Path(args.out).expanduser())
    print(json.dumps({
        "out_dir": str(Path(args.out).expanduser()),
        "index": str(Path(args.out).expanduser() / "index.html"),
        "data": str(Path(args.out).expanduser() / "data.json"),
        "runs": payload["summary"]["run_count"],
        "date_range": payload["summary"]["date_range"],
        "win_rate_ex_abandon": payload["summary"]["win_rate_ex_abandon"],
        "potion_missed_saves": len(payload["tables"]["potion_missed_saves"]),
        "shop_records": len(payload["tables"]["shop_records"]),
        "event_records": len(payload["tables"]["event_records"]),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
