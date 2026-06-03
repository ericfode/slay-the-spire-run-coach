#!/usr/bin/env python3
"""Generate a deeper coaching-oriented STS save-forensics website.

This script reuses the base parser in generate_site.py, then adds an
interpretive layer: choice-impact associations, decision chains, death-cluster
summaries, and run autopsies. It remains local, static, and dependency-free.
"""
from __future__ import annotations

import argparse
import collections
import importlib.util
import json
import math
import statistics
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple


def load_base_module(script_dir: Path):
    candidates = [script_dir / "generate_site.py", script_dir / "generate_sts_forensics_site.py"]
    module_path = next((p for p in candidates if p.exists()), None)
    if module_path is None:
        raise RuntimeError("Could not find base STS site generator: expected generate_site.py or generate_sts_forensics_site.py")
    spec = importlib.util.spec_from_file_location("sts_base_generator", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not import {module_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[attr-defined]
    return mod


def mean(values: Iterable[float]) -> float:
    vals = [float(v) for v in values if v is not None and not math.isnan(float(v))]
    return statistics.mean(vals) if vals else 0.0


def median(values: Iterable[float]) -> float:
    vals = [float(v) for v in values if v is not None and not math.isnan(float(v))]
    return statistics.median(vals) if vals else 0.0


def pct(n: float, d: float) -> float:
    return 100.0 * n / d if d else 0.0


def r1(x: Any) -> Optional[float]:
    if x is None:
        return None
    return round(float(x), 1)


def r2(x: Any) -> Optional[float]:
    if x is None:
        return None
    return round(float(x), 2)


def display_id(value: Any) -> str:
    if value is None:
        return "—"
    text = str(value)
    prefixes = ("CHARACTER.", "CARD.", "RELIC.", "POTION.", "ENCOUNTER.", "MONSTER.", "ACT.", "REST.", "EVENT.", "BOSS.", "ENCHANTMENT.", "BADGE.")
    for prefix in prefixes:
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    if ".pages." in text and ".options." in text:
        event = text.split(".pages.", 1)[0]
        opt = text.split(".options.", 1)[1].split(".title", 1)[0].split(".")[-1]
        text = f"{event} → {opt}"
    if text.endswith(".title"):
        text = text[:-6]
    text = text.replace("_", " ").replace(".", " · ")
    return " ".join(word if word.isupper() else word.capitalize() for word in text.split())


def save_token(value: Any) -> str:
    text = str(value or "")
    prefixes = ("CHARACTER.", "CARD.", "RELIC.", "POTION.", "ENCOUNTER.", "MONSTER.", "ACT.", "REST.", "EVENT.", "BOSS.", "ENCHANTMENT.", "BADGE.")
    for prefix in prefixes:
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    if text.endswith(".title"):
        text = text[:-6]
    return text.upper()


def candidate_save_ids(value: Any, prefix: str) -> List[str]:
    raw = str(value or "").strip()
    token = save_token(raw)
    candidates = []
    for candidate in (raw, token, f"{prefix}.{token}"):
        if candidate and candidate not in candidates:
            candidates.append(candidate)
    return candidates


def load_wiki_cache(script_dir: Path) -> Dict[str, Any]:
    candidates = [
        script_dir.parent / "references" / "sts2-wiki-cache.json",
        Path.home() / ".hermes" / "skills" / "gaming" / "slay-the-spire-run-coach" / "references" / "sts2-wiki-cache.json",
    ]
    for path in candidates:
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                return {}
    return {}


def compact_wiki_item(item: Dict[str, Any], category: str) -> Dict[str, Any]:
    return {
        "name": item.get("name"),
        "category": category,
        "kind": item.get("kind") or item.get("rarity") or item.get("type"),
        "rarity": item.get("rarity"),
        "character": item.get("character"),
        "effect": item.get("effect"),
        "url": item.get("url"),
        "save_ids": item.get("save_ids", [])[:8],
        "tags": item.get("context_tags", []),
    }


def build_wiki_lookup(cache: Dict[str, Any], category: str, index_key: str) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, str]]:
    items = {item.get("name"): item for item in cache.get(category, []) if item.get("name")}
    return items, cache.get("indexes", {}).get(index_key, {}) or {}


def resolve_wiki_item(raw: Any, prefix: str, items_by_name: Dict[str, Dict[str, Any]], index: Dict[str, str]) -> Optional[Dict[str, Any]]:
    for candidate in candidate_save_ids(raw, prefix):
        name = index.get(candidate)
        if name and name in items_by_name:
            return items_by_name[name]
    token = save_token(raw).replace("_", " ").lower()
    for name, item in items_by_name.items():
        if name and name.lower() == token:
            return item
    return None


def observed_wiki_rows(counter: collections.Counter, category: str, prefix: str, items_by_name: Dict[str, Dict[str, Any]], index: Dict[str, str], limit: int = 80) -> List[Dict[str, Any]]:
    rows = []
    for raw, count in counter.most_common(limit):
        item = resolve_wiki_item(raw, prefix, items_by_name, index)
        row = {
            "raw_id": raw,
            "count": count,
            "name": item.get("name") if item else display_id(raw),
            "kind": (item.get("kind") or item.get("rarity") or item.get("type")) if item else None,
            "effect": item.get("effect") if item else None,
            "url": item.get("url") if item else None,
            "resolved": bool(item),
        }
        rows.append(row)
    return rows


def build_wiki_context(payload: Dict[str, Any]) -> Dict[str, Any]:
    cache = load_wiki_cache(Path(__file__).resolve().parent)
    if not cache:
        return {"available": False, "note": "STS2 wiki cache not found."}
    relic_items, relic_index = build_wiki_lookup(cache, "relics", "relics_by_save_id")
    potion_items, potion_index = build_wiki_lookup(cache, "potions", "potions_by_save_id")
    enemy_items, enemy_index = build_wiki_lookup(cache, "enemies", "enemies_by_save_id")
    relics_seen: collections.Counter = collections.Counter()
    potions_seen: collections.Counter = collections.Counter()
    enemies_seen: collections.Counter = collections.Counter()
    for run in payload.get("runs", []):
        relics_seen.update(run.get("final_relics", []) or [])
        potions_seen.update(run.get("final_potions", []) or [])
        if run.get("death"):
            enemies_seen.update([run.get("death")])
        for node in run.get("nodes", []) or []:
            items = node.get("items", {}) or {}
            for key in ("bought_relics", "relic_choices", "relics_removed"):
                relics_seen.update(items.get(key, []) or [])
            for key in ("potion_used", "potion_discarded", "bought_potions", "potion_picks"):
                potions_seen.update(items.get(key, []) or [])
    last = latest_run(payload.get("runs", []))
    last_enemy = None
    last_relics: List[Dict[str, Any]] = []
    last_potions: List[Dict[str, Any]] = []
    if last:
        if last.get("death"):
            item = resolve_wiki_item(last.get("death"), "ENCOUNTER", enemy_items, enemy_index)
            last_enemy = observed_wiki_rows(collections.Counter({last.get("death"): 1}), "enemy", "ENCOUNTER", enemy_items, enemy_index, 1)[0]
            if item:
                last_enemy["name"] = item.get("name")
        last_relics = observed_wiki_rows(collections.Counter(last.get("final_relics", []) or []), "relic", "RELIC", relic_items, relic_index, 32)
        last_potions = observed_wiki_rows(collections.Counter(last.get("final_potions", []) or []), "potion", "POTION", potion_items, potion_index, 12)
    sources = [s for s in cache.get("sources", []) if s.get("key") in {"relics", "potions", "monsters", "elites", "bosses"}]
    observed_relics = observed_wiki_rows(relics_seen, "relic", "RELIC", relic_items, relic_index, 120)
    observed_potions = observed_wiki_rows(potions_seen, "potion", "POTION", potion_items, potion_index, 120)
    observed_enemies = observed_wiki_rows(enemies_seen, "enemy", "ENCOUNTER", enemy_items, enemy_index, 120)
    return {
        "available": True,
        "generated_at": cache.get("generated_at"),
        "source_note": cache.get("source_note"),
        "sources": sources,
        "counts": {
            "relics": len(cache.get("relics", [])),
            "potions": len(cache.get("potions", [])),
            "enemies": len(cache.get("enemies", [])),
            "cards": len(cache.get("cards", [])),
        },
        "observed": {
            "relics": observed_relics,
            "potions": observed_potions,
            "enemies": observed_enemies,
        },
        "all": {
            "relics": [compact_wiki_item(x, "relic") for x in cache.get("relics", [])],
            "potions": [compact_wiki_item(x, "potion") for x in cache.get("potions", [])],
            "enemies": [compact_wiki_item(x, "enemy") for x in cache.get("enemies", [])],
        },
        "last_run": {
            "death_enemy": last_enemy,
            "final_relics": last_relics,
            "final_potions": last_potions,
        },
    }


MINIATURE_TENT_TOKEN = "MINIATURE_TENT"



def is_miniature_tent_value(value: Any) -> bool:
    return save_token(value) == MINIATURE_TENT_TOKEN


def miniature_tent_floor(run: Dict[str, Any]) -> Optional[int]:
    floors: List[int] = []
    for node in sorted(run.get("nodes", []) or run.get("timeline_events", []), key=lambda n: n.get("floor") or 0):
        items = node.get("items", {}) or {}
        for key in ("bought_relics", "relic_choices", "relics_gained", "relics_obtained"):
            if any(is_miniature_tent_value(v) for v in (items.get(key) or [])):
                try:
                    floors.append(int(node.get("floor") or 0))
                except Exception:
                    pass
    if floors:
        return min(floors)
    if any(is_miniature_tent_value(v) for v in (run.get("final_relics") or [])):
        return 0
    return None


def rest_has_recovery(rest: Dict[str, Any]) -> bool:
    choices = [save_token(c) for c in (rest.get("choices") or [])]
    return bool((rest.get("hp_healed") or 0) > 0 or "HEAL" in choices or "MEND" in choices)


def rest_has_smith(rest: Dict[str, Any]) -> bool:
    choices = [save_token(c) for c in (rest.get("choices") or [])]
    return bool(rest.get("upgraded_cards") or "SMITH" in choices)


def all_options_campfire_active(run: Dict[str, Any], rest: Dict[str, Any]) -> bool:
    floor = miniature_tent_floor(run)
    if floor is None:
        return False
    try:
        rest_floor = int(rest.get("floor") or 0)
    except Exception:
        rest_floor = 0
    return rest_floor >= floor


def all_options_neutralizes_rest_tax(run: Dict[str, Any], rest: Dict[str, Any]) -> bool:
    return all_options_campfire_active(run, rest) and rest_has_recovery(rest) and rest_has_smith(rest)


def effective_rest_tax_records(run: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [r for r in (run.get("rest_records", []) or []) if r.get("campfire_tax") and not all_options_neutralizes_rest_tax(run, r)]


def rest_tax_stats(runs: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    visits = raw_tax = effective_tax = all_option_visits = neutralized = 0
    for run in runs:
        for rest in run.get("rest_records", []) or []:
            visits += 1
            if all_options_campfire_active(run, rest):
                all_option_visits += 1
            if rest.get("campfire_tax"):
                raw_tax += 1
                if all_options_neutralizes_rest_tax(run, rest):
                    neutralized += 1
                else:
                    effective_tax += 1
    return {
        "visits": visits,
        "raw_tax": raw_tax,
        "effective_tax": effective_tax,
        "all_option_visits": all_option_visits,
        "neutralized": neutralized,
        "effective_rate": r1(pct(effective_tax, visits)),
    }


def run_special_context(run: Dict[str, Any]) -> List[Dict[str, Any]]:
    notes: List[Dict[str, Any]] = []
    tent_floor = miniature_tent_floor(run)
    if tent_floor is not None:
        active_rests = [r for r in run.get("rest_records", []) or [] if all_options_campfire_active(run, r)]
        neutralized = [r for r in active_rests if all_options_neutralizes_rest_tax(run, r)]
        notes.append({
            "id": "miniature-tent",
            "title": "Miniature Tent changes campfire math",
            "floor": tent_floor,
            "effect": "You may choose any number of options at Rest Site.",
            "evidence": f"Acquired F{tent_floor}; {len(neutralized)}/{len(active_rests)} later rest sites combined recovery with smith/upgrades.",
            "coaching_rule": "Do not score those fires as Rest-vs-Smith opportunity costs. Ask whether the all-options fire was fully exploited.",
        })
    return notes


def outcome_counts(rows: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    c = collections.Counter(row.get("outcome") for row in rows)
    return {"wins": c.get("win", 0), "losses": c.get("loss", 0), "abandons": c.get("abandon", 0)}


def confidence_label(n: int, picked_n: Optional[int] = None, skipped_n: Optional[int] = None) -> str:
    floor = n if picked_n is None or skipped_n is None else min(picked_n, skipped_n)
    if n >= 24 and floor >= 8:
        return "sturdier"
    if n >= 12 and floor >= 4:
        return "usable"
    if n >= 6 and floor >= 2:
        return "thin"
    return "anecdote"


def get_metrics(payload: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    return {m["subset"]: m for m in payload["summary"].get("metrics", [])}


def run_last_gold(run: Dict[str, Any]) -> Optional[float]:
    if not run.get("nodes"):
        return None
    return run["nodes"][-1].get("summary", {}).get("current_gold")


def spend_per_floor(run: Dict[str, Any]) -> float:
    return (run.get("totals", {}).get("gold_spent", 0) or 0) / max(1, run.get("floors", 0) or 1)


def potion_per_floor(run: Dict[str, Any]) -> float:
    return (run.get("totals", {}).get("potion_used", 0) or 0) / max(1, run.get("floors", 0) or 1)


def removals_per_player(run: Dict[str, Any]) -> float:
    return (run.get("totals", {}).get("cards_removed", 0) or 0) / max(1, run.get("player_count", 1) or 1)


def starter_per_player(run: Dict[str, Any]) -> float:
    return (run.get("starter_count_total", 0) or 0) / max(1, run.get("player_count", 1) or 1)


def rest_tax_rate(run: Dict[str, Any]) -> float:
    rests = run.get("rest_records", [])
    if not rests:
        return 0.0
    return pct(len(effective_rest_tax_records(run)), len(rests))


def find_node(run: Dict[str, Any], floor: Any) -> Optional[Dict[str, Any]]:
    try:
        f = int(floor)
    except Exception:
        return None
    for node in run.get("nodes", []):
        if node.get("floor") == f:
            return node
    return None


def first_elite_record(run: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    first = run.get("first_elite")
    if not first:
        return None
    floor = first.get("floor")
    rec = next((e for e in run.get("elite_records", []) if e.get("floor") == floor), None)
    node = find_node(run, floor)
    return {
        "run_id": run["id"],
        "date": run.get("date"),
        "outcome": run.get("outcome"),
        "ascension": run.get("ascension"),
        "party": run.get("party"),
        "floor": floor,
        "act_floor": first.get("act_floor"),
        "fights_before": first.get("fights_before"),
        "rests_before": first.get("rests_before"),
        "shops_before": first.get("shops_before"),
        "entry_hp_pct": first.get("entry_hp_pct"),
        "entry_hp_pct_display": r1((first.get("entry_hp_pct") or 0) * 100) if first.get("entry_hp_pct") is not None else None,
        "damage_taken": (rec or {}).get("damage_taken") if rec else (node or {}).get("summary", {}).get("damage_taken"),
        "potions_used": (rec or {}).get("potions_used") if rec else (node or {}).get("items", {}).get("potion_used", []),
        "potions_used_count": len((rec or {}).get("potions_used") or (node or {}).get("items", {}).get("potion_used", []) or []),
        "death": run.get("death_display"),
        "floors": run.get("floors"),
    }


def choice_lifts(records: List[Dict[str, Any]], run_map: Dict[str, Dict[str, Any]], category: str, kind_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    groups: Dict[str, Dict[str, Any]] = {}
    for rec in records:
        if kind_filter and rec.get("kind") != kind_filter:
            continue
        rid = rec.get("id")
        run = run_map.get(rec.get("run_id"))
        if not rid or not run:
            continue
        g = groups.setdefault(rid, {
            "category": category,
            "id": rid,
            "display": rec.get("display") or display_id(rid),
            "offered_n": 0,
            "picked_n": 0,
            "skipped_n": 0,
            "picked_wins": 0,
            "picked_losses": 0,
            "picked_abandons": 0,
            "skipped_wins": 0,
            "skipped_losses": 0,
            "skipped_abandons": 0,
            "picked_depth_after": [],
            "skipped_depth_after": [],
            "picked_final_floor": [],
            "skipped_final_floor": [],
            "examples": [],
        })
        picked = bool(rec.get("picked"))
        outcome = run.get("outcome")
        after = max(0, (run.get("floors") or 0) - (rec.get("floor") or 0))
        g["offered_n"] += 1
        bucket = "picked" if picked else "skipped"
        g[f"{bucket}_n"] += 1
        if outcome == "win":
            g[f"{bucket}_wins"] += 1
        elif outcome == "loss":
            g[f"{bucket}_losses"] += 1
        elif outcome == "abandon":
            g[f"{bucket}_abandons"] += 1
        g[f"{bucket}_depth_after"].append(after)
        g[f"{bucket}_final_floor"].append(run.get("floors") or 0)
        if picked and len(g["examples"]) < 4:
            g["examples"].append({"run_id": run["id"], "date": run.get("date"), "floor": rec.get("floor"), "outcome": outcome, "death": run.get("death_display")})
    out: List[Dict[str, Any]] = []
    for g in groups.values():
        pn, sn = g["picked_n"], g["skipped_n"]
        p_non = g["picked_wins"] + g["picked_losses"]
        s_non = g["skipped_wins"] + g["skipped_losses"]
        p_wr = pct(g["picked_wins"], p_non)
        s_wr = pct(g["skipped_wins"], s_non)
        p_depth = mean(g.pop("picked_depth_after"))
        s_depth = mean(g.pop("skipped_depth_after"))
        p_floor = mean(g.pop("picked_final_floor"))
        s_floor = mean(g.pop("skipped_final_floor"))
        g.update({
            "picked_win_rate": r1(p_wr) if p_non else None,
            "skipped_win_rate": r1(s_wr) if s_non else None,
            "win_lift": r1(p_wr - s_wr) if p_non and s_non else None,
            "picked_depth_after": r1(p_depth) if pn else None,
            "skipped_depth_after": r1(s_depth) if sn else None,
            "depth_lift": r1(p_depth - s_depth) if pn and sn else None,
            "picked_final_floor": r1(p_floor) if pn else None,
            "skipped_final_floor": r1(s_floor) if sn else None,
            "confidence": confidence_label(g["offered_n"], pn, sn),
        })
        score = (g["depth_lift"] or 0) + ((g["win_lift"] or 0) / 5.0)
        g["impact_score"] = r1(score)
        if g["offered_n"] >= 5 and (pn > 0 or sn > 0):
            out.append(g)
    out.sort(key=lambda x: (x["confidence"] == "anecdote", -abs(x.get("impact_score") or 0), -x["offered_n"]))
    return out


def event_associations(records: List[Dict[str, Any]], run_map: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    groups: Dict[str, Dict[str, Any]] = {}
    for rec in records:
        rid = rec.get("id")
        run = run_map.get(rec.get("run_id"))
        if not rid or not run:
            continue
        g = groups.setdefault(rid, {"category": "event", "id": rid, "display": rec.get("display") or display_id(rid), "n": 0, "wins": 0, "losses": 0, "abandons": 0, "depth_after": [], "final_floor": [], "variables": collections.Counter(), "examples": []})
        g["n"] += 1
        outcome = run.get("outcome")
        if outcome == "win": g["wins"] += 1
        elif outcome == "loss": g["losses"] += 1
        elif outcome == "abandon": g["abandons"] += 1
        g["depth_after"].append(max(0, (run.get("floors") or 0) - (rec.get("floor") or 0)))
        g["final_floor"].append(run.get("floors") or 0)
        if rec.get("variables_text"):
            g["variables"].update([rec.get("variables_text")])
        if len(g["examples"]) < 3:
            g["examples"].append({"run_id": run["id"], "date": run.get("date"), "floor": rec.get("floor"), "outcome": outcome})
    out = []
    for g in groups.values():
        non = g["wins"] + g["losses"]
        variables = g.pop("variables")
        g.update({
            "win_rate": r1(pct(g["wins"], non)) if non else None,
            "avg_depth_after": r1(mean(g.pop("depth_after"))),
            "avg_final_floor": r1(mean(g.pop("final_floor"))),
            "common_variables": [k for k, _ in variables.most_common(3)],
            "confidence": confidence_label(g["n"]),
        })
        if g["n"] >= 3:
            out.append(g)
    out.sort(key=lambda x: (-x["n"], -(x.get("avg_final_floor") or 0)))
    return out


def leverage_points(payload: Dict[str, Any], first_elites: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    metrics = get_metrics(payload)
    wins = metrics.get("wins", {})
    losses = metrics.get("losses", {})
    runs = payload.get("runs", [])
    win_runs = [r for r in runs if r.get("outcome") == "win"]
    loss_runs = [r for r in runs if r.get("outcome") == "loss"]
    rest_stats_all = rest_tax_stats(runs)
    rest_stats_wins = rest_tax_stats(win_runs)
    rest_stats_losses = rest_tax_stats(loss_runs)
    death_records = payload["tables"].get("death_records", [])
    held = payload["tables"].get("potion_missed_saves", [])
    shop_summary = payload["summary"].get("shop_summary", {})
    fe_wins = [e for e in first_elites if e["outcome"] == "win" and e.get("entry_hp_pct") is not None]
    fe_losses = [e for e in first_elites if e["outcome"] == "loss" and e.get("entry_hp_pct") is not None]
    win_fe_hp = mean(e["entry_hp_pct"] * 100 for e in fe_wins)
    loss_fe_hp = mean(e["entry_hp_pct"] * 100 for e in fe_losses)
    points = [
        {
            "rank": 1,
            "id": "potion-timing",
            "title": "Potion timing",
            "diagnosis": "Potions are often preserved past the fights where they would buy HP, upgrades, or survival.",
            "wins": f"{wins.get('potions_per_floor', 0):.3f} uses/floor",
            "losses": f"{losses.get('potions_per_floor', 0):.3f} uses/floor",
            "gap": f"{pct((wins.get('potions_per_floor',0)-losses.get('potions_per_floor',0)), losses.get('potions_per_floor',0)):.1f}% more in wins",
            "evidence": f"{len(held)}/{len(death_records)} losses ended with potions held",
            "rule": "Before elites, bosses, and high-damage hallways, assign each potion to a concrete failure mode; if it appears, spend it.",
            "severity": "high",
        },
        {
            "rank": 2,
            "id": "shop-conversion",
            "title": "Gold conversion",
            "diagnosis": "Winning runs turn gold into power much faster; losses leave more value unconverted.",
            "wins": f"{wins.get('gold_per_floor',0):.2f} gold/floor",
            "losses": f"{losses.get('gold_per_floor',0):.2f} gold/floor",
            "gap": f"{pct((wins.get('gold_per_floor',0)-losses.get('gold_per_floor',0)), losses.get('gold_per_floor',0)):.1f}% more in wins",
            "evidence": f"{shop_summary.get('high_gold_low_spend',0)} high-gold / low-spend shops flagged",
            "rule": "Enter each shop with a priority order: remove, immediate power, fight-saving potion, or a named reason to skip.",
            "severity": "high",
        },
        {
            "rank": 3,
            "id": "removals",
            "title": "Deck cleanup",
            "diagnosis": "Wins remove more bad cards; losses draw more starter residue when fights become stricter.",
            "wins": f"{wins.get('removals_per_player',0):.2f} removals/player",
            "losses": f"{losses.get('removals_per_player',0):.2f} removals/player",
            "gap": f"{pct((wins.get('removals_per_player',0)-losses.get('removals_per_player',0)), losses.get('removals_per_player',0)):.1f}% more in wins",
            "evidence": f"starter residue: wins {wins.get('starter_per_player',0):.2f}/player vs losses {losses.get('starter_per_player',0):.2f}/player",
            "rule": "Track bad draws per shuffle; spend removes when the deck already has enough frontload to survive.",
            "severity": "high",
        },
        {
            "rank": 4,
            "id": "elite-readiness",
            "title": "First elite readiness",
            "diagnosis": "Early elite plans fail when taken with low HP or no potion commitment.",
            "wins": f"{win_fe_hp:.1f}% first-elite entry HP",
            "losses": f"{loss_fe_hp:.1f}% first-elite entry HP",
            "gap": f"{(win_fe_hp-loss_fe_hp):.1f} percentage-point HP gap",
            "evidence": "First elite ≤ floor 6 was 1W / 8L in this sample" if first_elites else "No first-elite records",
            "rule": "Do not take the first elite before floor 7 unless HP, frontload, and potion plan all pass inspection.",
            "severity": "medium",
        },
        {
            "rank": 5,
            "id": "campfire-debt",
            "title": "Campfire debt",
            "diagnosis": "Healing rests are often delayed bills from earlier damage; Miniature Tent runs are adjusted because recovery and smithing can coexist.",
            "wins": f"{rest_stats_wins.get('effective_rate',0):.1f}% effective tax/rest",
            "losses": f"{rest_stats_losses.get('effective_rate',0):.1f}% effective tax/rest",
            "gap": f"{rest_stats_all.get('effective_tax',0)}/{rest_stats_all.get('visits',0)} effective rest-site taxes; {rest_stats_all.get('neutralized',0)} neutralized by all-options campfires",
            "evidence": f"{rest_stats_all.get('all_option_visits',0)} rest sites occurred under Miniature Tent-style all-options context",
            "rule": "After every forced heal, look back one or two floors—unless all-options campfire context means the heal did not consume the smith/special-action budget.",
            "severity": "medium",
        },
    ]
    return points


def first_elite_bins(first_elites: List[Dict[str, Any]]) -> Dict[str, Any]:
    def bucket_floor(e: Dict[str, Any]) -> str:
        f = e.get("floor") or 0
        if f <= 6: return "≤6"
        if f <= 9: return "7–9"
        return "≥10"
    def bucket_hp(e: Dict[str, Any]) -> str:
        hp = e.get("entry_hp_pct")
        if hp is None: return "unknown"
        if hp < .75: return "<75%"
        if hp < .90: return "75–89%"
        return "≥90%"
    def summarize(bucket_fn):
        out = []
        for key, rows in collections.defaultdict(list, { }).items():
            pass
        groups: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
        for e in first_elites:
            groups[bucket_fn(e)].append(e)
        for key, rows in groups.items():
            c = outcome_counts(rows)
            out.append({
                "bucket": key,
                "n": len(rows),
                **c,
                "win_rate": r1(pct(c["wins"], c["wins"] + c["losses"])),
                "avg_depth": r1(mean(r.get("floors") or 0 for r in rows)),
                "avg_damage": r1(mean(r.get("damage_taken") or 0 for r in rows)),
                "avg_entry_hp": r1(mean((r.get("entry_hp_pct") or 0) * 100 for r in rows if r.get("entry_hp_pct") is not None)),
            })
        return out
    return {"by_floor": summarize(bucket_floor), "by_entry_hp": summarize(bucket_hp)}


def shop_conversion_bins(runs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    def bucket(run: Dict[str, Any]) -> str:
        spf = spend_per_floor(run)
        if spf < 10: return "<10 gold/floor"
        if spf < 20: return "10–20 gold/floor"
        return "≥20 gold/floor"
    groups: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    for r in runs:
        groups[bucket(r)].append(r)
    order = ["<10 gold/floor", "10–20 gold/floor", "≥20 gold/floor"]
    out = []
    for key in order:
        rows = groups.get(key, [])
        c = outcome_counts(rows)
        out.append({"bucket": key, "n": len(rows), **c, "win_rate": r1(pct(c["wins"], c["wins"] + c["losses"])), "avg_depth": r1(mean(r.get("floors") or 0 for r in rows)), "avg_spend_per_floor": r2(mean(spend_per_floor(r) for r in rows))})
    return out


def removal_bins(runs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    def bucket(run: Dict[str, Any]) -> str:
        val = removals_per_player(run)
        if val < 1: return "<1 removal/player"
        if val < 2: return "1–2 removals/player"
        return "≥2 removals/player"
    groups: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    for r in runs:
        groups[bucket(r)].append(r)
    order = ["<1 removal/player", "1–2 removals/player", "≥2 removals/player"]
    out = []
    for key in order:
        rows = groups.get(key, [])
        c = outcome_counts(rows)
        out.append({"bucket": key, "n": len(rows), **c, "win_rate": r1(pct(c["wins"], c["wins"] + c["losses"])), "avg_depth": r1(mean(r.get("floors") or 0 for r in rows)), "avg_starter_per_player": r2(mean(starter_per_player(r) for r in rows))})
    return out


def build_death_clusters(payload: Dict[str, Any], run_map: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    groups: Dict[str, List[Dict[str, Any]]] = collections.defaultdict(list)
    for d in payload["tables"].get("death_records", []):
        groups[d.get("death") or "unknown"].append(d)
    out = []
    for death, rows in groups.items():
        parties = collections.Counter(r.get("party") for r in rows)
        rooms = collections.Counter(r.get("room") for r in rows)
        preludes = []
        for row in rows:
            run = run_map.get(row.get("run_id"))
            if not run: continue
            floor = row.get("floor") or run.get("floors")
            before = [n for n in run.get("nodes", []) if n.get("floor", 0) < floor][-3:]
            if before:
                preludes.append(" › ".join(n.get("room", "?") for n in before))
        held = sum(1 for r in rows if r.get("final_potion_count", 0) > 0)
        avg_floor = mean(r.get("floor") or 0 for r in rows)
        rule = "Inspect entry HP, potion plan, and the previous three floors."
        if "ELITE" in death:
            rule = "Before this elite, name the potion/fallback plan; do not enter low HP without a bail path."
        if "BOSS" in death:
            rule = "Audit final shop, final rest choices, potion assignment, and whether gold became boss power."
        out.append({
            "death": death,
            "display": display_id(death),
            "losses": len(rows),
            "avg_floor": r1(avg_floor),
            "held_potion_deaths": held,
            "held_rate": r1(pct(held, len(rows))),
            "common_party": parties.most_common(1)[0][0] if parties else "—",
            "common_room": rooms.most_common(1)[0][0] if rooms else "—",
            "common_prelude": collections.Counter(preludes).most_common(1)[0][0] if preludes else "—",
            "review_rule": rule,
            "runs": [r.get("run_id") for r in rows],
        })
    out.sort(key=lambda r: (-r["losses"], -(r.get("held_potion_deaths") or 0), r["display"]))
    return out


def run_issues(run: Dict[str, Any]) -> List[Dict[str, Any]]:
    issues = []
    final_gold = run_last_gold(run) or 0
    spf = spend_per_floor(run)
    ppf = potion_per_floor(run)
    rpp = removals_per_player(run)
    spp = starter_per_player(run)
    first = run.get("first_elite") or {}
    if run.get("outcome") == "loss" and run.get("final_potion_count", 0) > 0:
        issues.append({"id": "potion-timing", "label": "Potion timing", "severity": "high", "evidence": f"Died with {run.get('final_potion_count')} potion(s); {ppf:.3f} uses/floor."})
    if run.get("outcome") == "loss" and final_gold >= 250:
        issues.append({"id": "unspent-gold", "label": "Unspent gold", "severity": "high", "evidence": f"Ended with {int(final_gold)} gold."})
    if run.get("floors", 0) >= 17 and spf < 12:
        issues.append({"id": "shop-conversion", "label": "Low shop conversion", "severity": "medium", "evidence": f"Only {spf:.1f} gold spent/floor after reaching F{run.get('floors')}."})
    if spp >= 7:
        issues.append({"id": "starter-residue", "label": "Starter residue", "severity": "medium", "evidence": f"{spp:.1f} Strike/Defend-like cards per player at end."})
    if rpp < 1 and run.get("floors", 0) >= 16:
        issues.append({"id": "low-removal", "label": "Low removal volume", "severity": "medium", "evidence": f"{rpp:.1f} removals/player."})
    if first:
        hp = first.get("entry_hp_pct")
        if (first.get("floor") or 99) <= 6 or (hp is not None and hp < .75):
            issues.append({"id": "elite-readiness", "label": "Elite readiness", "severity": "high" if run.get("death_room") == "elite" else "medium", "evidence": f"First elite F{first.get('floor')}, entry HP {hp*100:.1f}%" if hp is not None else f"First elite F{first.get('floor')}."})
    if rest_tax_rate(run) >= 85 and len(run.get("rest_records", [])) >= 3:
        issues.append({"id": "campfire-debt", "label": "Campfire debt", "severity": "low", "evidence": f"{rest_tax_rate(run):.0f}% of rest sites healed/mended."})
    if run.get("outcome") == "loss" and run.get("death_room") == "boss" and (run.get("death_floor") or 0) >= 39:
        issues.append({"id": "boss-conversion", "label": "Boss conversion", "severity": "high", "evidence": f"Reached F{run.get('death_floor')} boss; review Act 3 conversion and final rest/shop."})
    return issues[:6]


def run_verdict(run: Dict[str, Any], issues: List[Dict[str, Any]]) -> str:
    if run.get("outcome") == "win":
        return "Win: enough conversion reached the end state. Use this as a comparison run."
    if run.get("outcome") == "abandon":
        return "Abandoned / censored: useful for early path signals, weak for final conclusions."
    if not issues:
        return "Loss with no single obvious macro leak from save data; inspect the resource curve and death prelude."
    top = issues[0]["label"]
    if top == "Potion timing":
        return "Likely potion-timing failure: resources remained in inventory at the terminal fight."
    if top == "Unspent gold":
        return "Likely economy-conversion failure: gold remained abstract when the run needed power."
    if top == "Elite readiness":
        return "Likely elite-readiness failure: the path asked for a fight the deck/resources had not earned."
    if top == "Boss conversion":
        return "Likely boss-readiness failure: the run reached the exam but did not convert enough before it."
    return f"Primary macro signal: {top}."


def important_items(node: Dict[str, Any]) -> str:
    items = node.get("items", {})
    parts = []
    labels = [
        ("potion_used", "used"), ("potion_discarded", "discarded"), ("bought_potions", "bought potion"),
        ("bought_relics", "bought relic"), ("cards_removed", "removed"), ("upgraded_cards", "upgraded"),
        ("card_picks", "picked"), ("event_choices", "event"), ("ancient_choices", "ancient"),
    ]
    for key, label in labels:
        vals = items.get(key) or []
        if vals:
            parts.append(f"{label}: {', '.join(display_id(v) for v in vals[:3])}")
    return "; ".join(parts)


def run_inflections(run: Dict[str, Any]) -> List[Dict[str, Any]]:
    points: List[Dict[str, Any]] = []
    nodes = run.get("nodes", [])
    node_by_floor = {n.get("floor"): n for n in nodes}
    first = first_elite_record(run)
    if first:
        points.append({
            "floor": first.get("floor"), "kind": "First elite", "severity": "high" if (first.get("floor") or 99) <= 6 or ((first.get("entry_hp_pct") or 1) < .75) else "medium",
            "state": f"Entry HP {r1((first.get('entry_hp_pct') or 0)*100)}%, after {first.get('fights_before')} fights",
            "choice": f"Took elite on floor {first.get('floor')}; potions used: {len(first.get('potions_used') or [])}",
            "result": f"Damage {first.get('damage_taken')}; run ended F{run.get('floors')}",
            "why": "This is the first major readiness check: HP buffer, frontload, and potion plan meet the path.",
        })
    high_damage = sorted([n for n in nodes if (n.get("summary", {}).get("damage_taken") or 0) >= 35], key=lambda n: n.get("summary", {}).get("damage_taken") or 0, reverse=True)[:4]
    for n in high_damage:
        points.append({
            "floor": n.get("floor"), "kind": "Damage spike", "severity": "high" if (n.get("summary", {}).get("damage_taken") or 0) >= 70 else "medium",
            "state": f"{n.get('room_label')} · HP {r1((n.get('summary',{}).get('hp_pct') or 0)*100)}% · gold {int(n.get('summary',{}).get('current_gold') or 0)}",
            "choice": important_items(n) or "No logged conversion on this floor",
            "result": f"Took {int(n.get('summary',{}).get('damage_taken') or 0)} damage; healed {int(n.get('summary',{}).get('hp_healed') or 0)}",
            "why": "Damage spikes usually become potion decisions now or campfire debt later.",
        })
    for shop in run.get("shop_records", []):
        if shop.get("high_gold_low_spend") or (shop.get("entry_gold") or 0) >= 250:
            points.append({
                "floor": shop.get("floor"), "kind": "Shop conversion", "severity": "high" if shop.get("high_gold_low_spend") else "medium",
                "state": f"Entry gold {shop.get('entry_gold')}; after shop {shop.get('after_gold')}",
                "choice": f"Spent {shop.get('spent')}; relics {len(shop.get('bought_relics') or [])}, potions {len(shop.get('bought_potions') or [])}, removals {len(shop.get('cards_removed') or [])}",
                "result": "High-gold / low-spend flag" if shop.get("high_gold_low_spend") else "Large shop opportunity",
                "why": "Gold only affects fights after it becomes removal, potion, relic, or immediate deck power.",
            })
    for rest in run.get("rest_records", []):
        if rest.get("campfire_tax") and all_options_neutralizes_rest_tax(run, rest):
            if (rest.get("damage_previous_node") or 0) >= 25:
                points.append({
                    "floor": rest.get("floor"), "kind": "All-options campfire", "severity": "low",
                    "state": f"Miniature Tent active · previous node damage {rest.get('damage_previous_node')}; healed {rest.get('hp_healed')}",
                    "choice": f"Rest choices: {', '.join(display_id(x) for x in (rest.get('choices') or []))}; upgrades: {', '.join(display_id(x) for x in (rest.get('upgraded_cards') or [])) or 'none'}",
                    "result": "Recovery and smithing coexisted",
                    "why": "Miniature Tent changes this from missed-upgrade debt into an all-options conversion checkpoint.",
                })
            continue
        if rest.get("campfire_tax") and (rest.get("damage_previous_node") or 0) >= 25:
            points.append({
                "floor": rest.get("floor"), "kind": "Campfire debt", "severity": "medium",
                "state": f"Previous node damage {rest.get('damage_previous_node')}; healed {rest.get('hp_healed')}",
                "choice": f"Rest choice: {', '.join(display_id(x) for x in (rest.get('choices') or []))}; upgrades: {', '.join(display_id(x) for x in (rest.get('upgraded_cards') or [])) or 'none'}",
                "result": "Recovery consumed rest-site equity",
                "why": "This is where previous damage becomes a missed upgrade or delayed scaling.",
            })
    if run.get("outcome") == "loss":
        death_node = node_by_floor.get(run.get("death_floor")) or (nodes[-1] if nodes else {})
        points.append({
            "floor": run.get("death_floor") or run.get("floors"), "kind": "Terminal fight", "severity": "fatal",
            "state": f"Death: {run.get('death_display')} · final gold {int(run_last_gold(run) or 0)} · final potions {run.get('final_potion_count')}",
            "choice": important_items(death_node) or "No terminal conversion logged",
            "result": f"Run ended on floor {run.get('floors')}",
            "why": "Terminal state; read backward to find which earlier resource failed to convert.",
        })
    # Sort and dedupe by floor/kind, preserving high-signal points.
    seen = set()
    out = []
    for p in sorted(points, key=lambda x: (x.get("floor") or 0, {"fatal": 3, "high": 2, "medium": 1, "low": 0}.get(x.get("severity"), 0))):
        key = (p.get("floor"), p.get("kind"))
        if key in seen:
            continue
        seen.add(key)
        out.append(p)
    return out[:14]


def build_autopsies(runs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for run in runs:
        issues = run_issues(run)
        out.append({
            "run_id": run["id"],
            "date": run.get("date"),
            "outcome": run.get("outcome"),
            "ascension": run.get("ascension"),
            "party": run.get("party"),
            "floors": run.get("floors"),
            "death": run.get("death_display"),
            "seed": run.get("seed"),
            "verdict": run_verdict(run, issues),
            "issues": issues,
            "key_metrics": {
                "potions_per_floor": r2(potion_per_floor(run)),
                "gold_per_floor": r2(spend_per_floor(run)),
                "removals_per_player": r2(removals_per_player(run)),
                "starter_per_player": r2(starter_per_player(run)),
                "final_gold": run_last_gold(run),
                "final_potions": run.get("final_potion_count"),
                "rest_tax_rate": r1(rest_tax_rate(run)),
            },
            "inflections": run_inflections(run),
        })
    return out


def build_decision_chains(payload: Dict[str, Any], run_map: Dict[str, Dict[str, Any]], first_elites: List[Dict[str, Any]]) -> Dict[str, Any]:
    losses = [r for r in payload["runs"] if r.get("outcome") == "loss"]
    held_losses = [r for r in losses if r.get("final_potion_count", 0) > 0]
    empty_losses = [r for r in losses if r.get("final_potion_count", 0) == 0]
    high_gold_low = [s for s in payload["tables"].get("shop_records", []) if s.get("high_gold_low_spend")]
    for s in high_gold_low:
        run = run_map.get(s.get("run_id"))
        if run:
            s["later_death"] = run.get("death_display")
            s["final_gold"] = run_last_gold(run)
            s["starter_per_player"] = r2(starter_per_player(run))
            s["floors_after_shop"] = (run.get("floors") or 0) - (s.get("floor") or 0)
    rest_debts = []
    for rest in payload["tables"].get("rest_records", []):
        if rest.get("campfire_tax") and (rest.get("damage_previous_node") or 0) >= 25:
            run = run_map.get(rest.get("run_id"))
            if run and all_options_neutralizes_rest_tax(run, rest):
                continue
            row = dict(rest)
            if run:
                row["later_death"] = run.get("death_display")
                row["floors_after_rest"] = (run.get("floors") or 0) - (rest.get("floor") or 0)
            rest_debts.append(row)
    rest_debts.sort(key=lambda r: (-(r.get("damage_previous_node") or 0), r.get("floor") or 0))
    first_elite_rows = sorted(first_elites, key=lambda e: (e.get("date") or "", e.get("floor") or 0))
    return {
        "potion_chain": {
            "title": "Potion timing chain",
            "claim": "Losses often preserve potions past the point where they could protect HP, elites, or rest-site equity.",
            "held_losses": len(held_losses),
            "losses": len(losses),
            "held_rate": r1(pct(len(held_losses), len(losses))),
            "held_avg_final_potions": r2(mean(r.get("final_potion_count") or 0 for r in held_losses)),
            "held_potions_per_floor": r2(mean(potion_per_floor(r) for r in held_losses)),
            "empty_potions_per_floor": r2(mean(potion_per_floor(r) for r in empty_losses)),
            "death_rooms": [{"room": k, "count": v} for k, v in collections.Counter(r.get("death_room") or "unknown" for r in held_losses).most_common()],
            "rule": "Use potions to prevent forced rests and lethal tempo loss, not only as a last-turn panic button.",
            "evidence_rows": payload["tables"].get("potion_missed_saves", [])[:30],
        },
        "gold_chain": {
            "title": "Gold → power chain",
            "claim": "Gold has no combat text until converted into removal, potion, relic, or immediate deck power.",
            "high_gold_low_spend_count": len(high_gold_low),
            "rows": sorted(high_gold_low, key=lambda s: (s.get("date") or "", s.get("floor") or 0))[:40],
            "rule": "At each shop, write the purchase priority before looking at shiny objects.",
        },
        "rest_chain": {
            "title": "Damage → campfire debt chain",
            "claim": "A forced heal is usually the bill for a previous fight; the hidden cost is the upgrade or special rest action not taken.",
            "rows": rest_debts[:50],
            "rule": "After each heal/mend, inspect the previous damage spike and ask whether a potion or path bailout should have bought the upgrade.",
        },
        "elite_chain": {
            "title": "First elite readiness chain",
            "claim": "The first elite is a readiness checkpoint: floor timing, entry HP, fights before, and potion commitment.",
            "rows": first_elite_rows,
            "rule": "Floor ≤6 or HP <75% should require an explicit potion/frontload reason, not optimism wearing a helmet.",
        },
    }


def numeric_run_id(run: Dict[str, Any]) -> int:
    try:
        return int(run.get("id") or 0)
    except Exception:
        return 0


def latest_run(runs: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not runs:
        return None
    return max(runs, key=lambda r: (str(r.get("date") or ""), numeric_run_id(r)))


def spend_bucket_label(value: float) -> str:
    if value < 10:
        return "<10 gold/floor"
    if value < 20:
        return "10–20 gold/floor"
    return "≥20 gold/floor"


def bin_by_bucket(rows: List[Dict[str, Any]], bucket: str) -> Optional[Dict[str, Any]]:
    return next((r for r in rows if r.get("bucket") == bucket), None)


def bin_sentence(current: Optional[Dict[str, Any]], better: Optional[Dict[str, Any]]) -> str:
    if not current:
        return "Local bucket comparison unavailable."
    text = f"Local {current.get('bucket')} bucket: {current.get('win_rate')}% win rate, avg depth {current.get('avg_depth')} over n={current.get('n')}."
    if better and better is not current:
        text += f" The {better.get('bucket')} bucket shows {better.get('win_rate')}% win rate, avg depth {better.get('avg_depth')} over n={better.get('n')}."
    return text


def advice_delta_for_inflection(point: Dict[str, Any]) -> str:
    kind = point.get("kind")
    if kind == "Shop conversion":
        return "Advice would force this to become removal, potion, relic/immediate power, or an explicit skip-with-reason; carrying gold forward is not the default."
    if kind == "Campfire debt":
        return "Advice targets the previous fight: spend resources early enough that this rest can become a smith, not merely a repair receipt."
    if kind == "All-options campfire":
        return "Advice preserves this as the exception: under Miniature Tent, recovery plus smithing is conversion, not debt."
    if kind == "First elite":
        return "Advice would require a named frontload/potion plan before accepting the elite line; if the plan is thin, route for optionality."
    if kind == "Damage spike":
        return "Advice asks whether a potion, shop buy, or path bail should happen before this damage becomes campfire debt."
    if kind == "Terminal fight":
        return "Advice cannot rewrite the final turn; it tries to make the terminal fight test a converted deck instead of abstract resources."
    return "Advice would make this floor an explicit checkpoint rather than a passive ledger entry."


def build_last_run_report(
    payload: Dict[str, Any],
    autopsies: List[Dict[str, Any]],
    shop_bins: List[Dict[str, Any]],
    removal_bins: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    run = latest_run(payload.get("runs", []))
    if not run:
        return None
    autopsy = next((a for a in autopsies if a.get("run_id") == run.get("id")), None)
    if not autopsy:
        return None
    issue_ids = {i.get("id") for i in autopsy.get("issues", [])}
    shops = [s for s in payload["tables"].get("shop_records", []) if s.get("run_id") == run.get("id")]
    rests = [s for s in payload["tables"].get("rest_records", []) if s.get("run_id") == run.get("id")]
    final_gold = run_last_gold(run) or 0
    spf = spend_per_floor(run)
    ppf = potion_per_floor(run)
    rpp = removals_per_player(run)
    spp = starter_per_player(run)
    current_shop_bin = bin_by_bucket(shop_bins, spend_bucket_label(spf))
    better_shop_bin = bin_by_bucket(shop_bins, "≥20 gold/floor")
    removal_bucket = "<1 removal/player" if rpp < 1 else "1–2 removals/player" if rpp < 2 else "≥2 removals/player"
    current_removal_bin = bin_by_bucket(removal_bins, removal_bucket)
    better_removal_bin = bin_by_bucket(removal_bins, "≥2 removals/player")
    interventions: List[Dict[str, Any]] = []
    special_context = run_special_context(run)

    for note in special_context:
        if note.get("id") == "miniature-tent":
            interventions.append({
                "title": "Read campfires through Miniature Tent",
                "trigger": note.get("evidence"),
                "advice": "Treat every later Rest Site as an all-options conversion point. Healing is not automatically a missed smith when Smith also happened; the question becomes whether every valuable option was actually used.",
                "if_taken": "The run-coach should preserve this as a success pattern: buy/obtain Miniature Tent early, then convert fires into recovery plus upgrades rather than arguing with a false Rest-vs-Smith tradeoff.",
                "evidence": note.get("effect"),
                "confidence": "high",
            })

    high_gold_shop = next((s for s in shops if s.get("high_gold_low_spend")), None)
    biggest_shop = max(shops, key=lambda s: s.get("entry_gold") or 0, default=None)
    shop_anchor = high_gold_shop or biggest_shop
    if issue_ids.intersection({"unspent-gold", "shop-conversion"}) or final_gold >= 250:
        trigger = f"Final boss state held {int(final_gold)} gold; run spent {spf:.1f} gold/floor."
        if shop_anchor:
            trigger = f"F{shop_anchor.get('floor')} shop: entered with {shop_anchor.get('entry_gold')} gold, spent {shop_anchor.get('spent')}, left {shop_anchor.get('after_gold')}; final boss still held {int(final_gold)} gold."
        interventions.append({
            "title": "Convert gold before it becomes score text",
            "trigger": trigger,
            "advice": "At each shop, decide in this order: removal, immediate fight power, boss/elite potion, then only skip if the inventory genuinely misses. If the last shop is already behind you, gold is now decorative.",
            "if_taken": "This probably changes the final failure from ‘Queen Boss while carrying abstract gold’ into a cleaner boss-readiness test with more power, removals, or potion equity already converted.",
            "evidence": bin_sentence(current_shop_bin, better_shop_bin),
            "confidence": "medium",
        })

    if "campfire-debt" in issue_ids or rest_tax_rate(run) >= 75:
        tax_rests = effective_rest_tax_records(run)
        heavy = max(tax_rests, key=lambda r: r.get("damage_previous_node") or 0, default=None)
        trigger = f"{len(tax_rests)}/{len(rests)} rest sites were effective heals/mends after all-options adjustments."
        if heavy:
            trigger += f" Largest: F{heavy.get('floor')} after {heavy.get('damage_previous_node')} previous-node damage."
        interventions.append({
            "title": "Spend resources before they become forced heals",
            "trigger": trigger,
            "advice": "When a fight threatens to turn the next fire into HEAL, spend the potion or accept the less greedy line. If Miniature Tent is active and Smith still happens, mark the fire as recovery-plus-conversion rather than missed scaling.",
            "if_taken": "Several forced heals can plausibly become upgrades instead; all-options campfires are the explicit exception where the upgrade may already have happened.",
            "evidence": f"This run's effective rest-tax rate was {rest_tax_rate(run):.0f}%; it healed/mended for {run.get('totals', {}).get('hp_healed', 0)} total HP.",
            "confidence": "medium",
        })

    if "potion-timing" in issue_ids or (run.get("outcome") == "loss" and run.get("final_potion_count", 0) > 0):
        interventions.append({
            "title": "Assign potions before the lethal turn",
            "trigger": f"Run ended with {run.get('final_potion_count', 0)} potion(s), using {ppf:.2f} potions/floor.",
            "advice": "Before elites, bosses, and ugly Act 2 hallways, name the potion’s job before playing turn one. If its job is to prevent a rest, use it early enough to matter.",
            "if_taken": "The terminal state may still be a loss, but it stops being an inventory-latency loss; the next failure mode becomes visible instead of hidden under unused consumables.",
            "evidence": "Potion counterfactuals are strongest when potions remain at death; otherwise this is a timing audit, not a conviction.",
            "confidence": "medium",
        })

    if "elite-readiness" in issue_ids:
        first = run.get("first_elite") or {}
        interventions.append({
            "title": "Make the first elite earn its invitation",
            "trigger": f"First elite F{first.get('floor')} at {r1((first.get('entry_hp_pct') or 0) * 100)}% entry HP after {first.get('fights_before')} fights.",
            "advice": "Take the first elite only with floor ≥7, HP ≥75%, or a named exception: frontload plus potion plan. Otherwise choose the branch that lets you bail.",
            "if_taken": "The run either enters the elite with a real damage plan or keeps enough HP/campfire equity that the next rest is not pre-spent.",
            "evidence": "This is a readiness rule, not an anti-elite rule; wins still need elite rewards, just not blind optimism wearing armor.",
            "confidence": "low",
        })

    if "starter-residue" in issue_ids or "low-removal" in issue_ids:
        interventions.append({
            "title": "Protect draw quality with removals",
            "trigger": f"Finished with {spp:.1f} starter-like cards/player and {rpp:.1f} removals/player.",
            "advice": "Use shops/events to reduce starter residue unless a stronger immediate purchase is clearly saving the next fight.",
            "if_taken": "Later turns draw fewer blanks, so boss turns ask the actual deck to work rather than asking Strike and Defend to make a late-career comeback.",
            "evidence": bin_sentence(current_removal_bin, better_removal_bin),
            "confidence": "medium",
        })

    if "boss-conversion" in issue_ids or (run.get("outcome") == "loss" and (run.get("death_room") == "boss" or "BOSS" in str(run.get("death_display") or ""))):
        interventions.append({
            "title": "Run the boss-readiness audit before the exam",
            "trigger": f"Reached F{run.get('floors')} and died to {run.get('death_display')}; final potions {run.get('final_potion_count')}, final gold {int(final_gold)}.",
            "advice": "Before the final act boss path locks, ask: scaling, block plan, burst answer, potion assignment. Missing one means the next shop/fire/event is not optional flavor text.",
            "if_taken": "The likely upside is not a guaranteed win; it is entering Queen Boss with fewer unresolved resource questions and a more legible loss if the deck still fails.",
            "evidence": "Save data has no combat turns, so this projection is deliberately macro-level.",
            "confidence": "medium",
        })

    if not interventions:
        interventions.append({
            "title": "Preserve the template, inspect the texture",
            "trigger": "No major macro leak was flagged by the save-derived rules.",
            "advice": "Use the autopsy lab to inspect card-specific and fight-specific texture; the aggregate advice has less to say here.",
            "if_taken": "Following the general protocol probably preserves the run shape rather than changing the headline outcome.",
            "evidence": "This is where screenshots or combat logs would outperform save forensics.",
            "confidence": "low",
        })

    critical_floors = []
    for p in (autopsy.get("inflections") or [])[:12]:
        critical_floors.append({
            "floor": p.get("floor"),
            "kind": p.get("kind"),
            "severity": p.get("severity"),
            "observed": f"{p.get('state')} · {p.get('choice')} → {p.get('result')}",
            "if_advice": advice_delta_for_inflection(p),
        })

    if run.get("outcome") == "win":
        projection = "The latest run is a win, so the counterfactual is conservative: preserve the successful conversion pattern and compare it against nearby losses."
    elif issue_ids.intersection({"unspent-gold", "shop-conversion"}) and "boss-conversion" in issue_ids:
        projection = "The advice most likely changes this from a Queen Boss loss with unconverted economy into a Queen Boss attempt where the economy has already become deck power. Not a promised win; a cleaner exam."
    elif "potion-timing" in issue_ids:
        projection = "The advice most likely removes the held-potion failure mode first. If the run still dies, at least the next failure is honest enough to identify."
    else:
        projection = "The advice most likely improves the resource curve rather than proving a different outcome. The save file gives macro counterfactuals, not alternate timelines in tasteful fonts."

    return {
        "run_id": run.get("id"),
        "headline": f"Last run: {run.get('date')} · {str(run.get('outcome') or '').upper()} · F{run.get('floors')} · {run.get('party')}",
        "caveat": "Counterfactuals here are advice projections from local save associations and the run autopsy. They are not claims that one click deterministically wins the run.",
        "projection": projection,
        "summary": {
            "date": run.get("date"),
            "outcome": run.get("outcome"),
            "ascension": run.get("ascension"),
            "party": run.get("party"),
            "floors": run.get("floors"),
            "death": run.get("death_display"),
            "seed": run.get("seed"),
        },
        "verdict": autopsy.get("verdict"),
        "special_context": special_context,
        "issues": autopsy.get("issues", []),
        "key_metrics": autopsy.get("key_metrics", {}),
        "interventions": interventions[:6],
        "critical_floors": critical_floors,
    }


def build_analysis(payload: Dict[str, Any]) -> Dict[str, Any]:
    runs = payload["runs"]
    run_map = {r["id"]: r for r in runs}
    first_elites = [e for r in runs for e in [first_elite_record(r)] if e]
    card_lifts = choice_lifts(payload["tables"].get("card_choice_records", []), run_map, "card")
    relic_lifts = choice_lifts(payload["tables"].get("relic_choice_records", []), run_map, "relic")
    ancient_lifts = choice_lifts(payload["tables"].get("ancient_records", []), run_map, "ancient")
    potion_lifts = choice_lifts(payload["tables"].get("potion_records", []), run_map, "potion", kind_filter="potion_offer")
    all_lifts = card_lifts + relic_lifts + ancient_lifts + potion_lifts
    all_lifts.sort(key=lambda x: (x["confidence"] == "anecdote", -abs(x.get("impact_score") or 0), -x["offered_n"]))
    autopsies = build_autopsies(runs)
    shop_bins = shop_conversion_bins(runs)
    removals = removal_bins(runs)
    analysis = {
        "model_note": "Impact here means observed association in local run history, usually conditional on being offered an option or reaching a decision point. It is not causal proof: no turn-by-turn combat log, no shop inventory, no unchosen map paths, and small samples.",
        "wiki_context": build_wiki_context(payload),
        "leverage_points": leverage_points(payload, first_elites),
        "last_run": build_last_run_report(payload, autopsies, shop_bins, removals),
        "choice_lifts": {
            "all": all_lifts[:200],
            "card": card_lifts[:120],
            "relic": relic_lifts[:100],
            "ancient": ancient_lifts[:100],
            "potion": potion_lifts[:100],
        },
        "event_associations": event_associations(payload["tables"].get("event_records", []), run_map)[:120],
        "decision_chains": build_decision_chains(payload, run_map, first_elites),
        "death_clusters": build_death_clusters(payload, run_map),
        "first_elites": first_elites,
        "first_elite_bins": first_elite_bins(first_elites),
        "shop_conversion_bins": shop_bins,
        "removal_bins": removals,
        "autopsies": autopsies,
        "next_run_protocol": [
            "Before first elite: require floor ≥7, entry HP ≥75%, or a named exception backed by frontload and potion plan.",
            "At every shop: choose removal / immediate power / fight-saving potion / skip-with-reason before browsing.",
            "Spend potions to prevent campfire debt. A potion that buys an upgrade has already scaled.",
            "After each forced heal, inspect the previous two floors—unless Miniature Tent/all-options context means recovery and smithing both happened.",
            "Track starter residue per player. If it is still above ~7/player after Act 1, draw quality is becoming a boss problem.",
        ],
    }
    return analysis


HTML = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>STS Coaching Brief · Choice Impact</title>
<style>
:root{
  --bg:#0e0b10;--bg2:#161019;--panel:#211924;--panel2:#2a2030;--ink:#f4efe4;--muted:#b9adbe;--dim:#827686;--line:#3b3042;
  --accent:#f6b352;--orange:#d86f45;--red:#f2767a;--green:#73d18a;--blue:#74b9ff;--purple:#b392f0;--shadow:rgba(0,0,0,.38);
  --sans:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;--mono:ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,"Liberation Mono",monospace;
}
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:radial-gradient(900px 520px at 12% -10%,rgba(216,111,69,.20),transparent 62%),radial-gradient(820px 520px at 88% 0%,rgba(116,185,255,.12),transparent 62%),linear-gradient(180deg,#0c090d,#120e14 48%,#0a080b);color:var(--ink);font-family:var(--sans);line-height:1.45}a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}code{font-family:var(--mono);color:#ffdca6}.hero{padding:52px clamp(18px,4vw,64px) 26px;border-bottom:1px solid rgba(255,255,255,.07)}.eyebrow{font:800 12px/1 var(--mono);letter-spacing:.14em;text-transform:uppercase;color:var(--accent)}h1{font-size:clamp(40px,7vw,88px);letter-spacing:-.06em;line-height:.88;margin:14px 0 14px;max-width:1120px}.hero p{max-width:920px;color:var(--muted);font-size:clamp(16px,2vw,20px)}.receipt{display:flex;gap:10px;flex-wrap:wrap;margin-top:22px}.pill,.badge{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);background:rgba(33,25,36,.78);border-radius:999px;padding:7px 10px;color:var(--muted);font:800 11px/1 var(--mono);white-space:nowrap}.badge{padding:4px 8px;margin:1px 3px 1px 0}.badge.high,.badge.fatal{color:#ffd0d2;border-color:rgba(242,118,122,.45);background:rgba(242,118,122,.12)}.badge.medium{color:#ffe8a6;border-color:rgba(246,179,82,.45);background:rgba(246,179,82,.11)}.badge.low{color:#c9ddff;border-color:rgba(116,185,255,.35);background:rgba(116,185,255,.10)}.badge.win{color:#bdf4c9;border-color:rgba(115,209,138,.35);background:rgba(115,209,138,.10)}.badge.loss{color:#ffc6c8;border-color:rgba(242,118,122,.38);background:rgba(242,118,122,.10)}.badge.abandon{color:#ffe8a6;border-color:rgba(255,209,102,.35);background:rgba(255,209,102,.09)}nav{position:sticky;top:0;z-index:20;display:flex;gap:8px;overflow:auto;padding:10px clamp(18px,4vw,64px);background:rgba(14,11,16,.88);backdrop-filter:blur(14px);border-bottom:1px solid rgba(255,255,255,.07)}nav a{flex:0 0 auto;color:var(--muted);font-size:13px;padding:8px 10px;border-radius:999px;border:1px solid transparent}nav a:hover{color:var(--ink);background:rgba(255,255,255,.04);border-color:var(--line);text-decoration:none}main{padding:26px clamp(18px,4vw,64px) 78px}section{margin:34px 0 58px;scroll-margin-top:72px}.section-head{display:flex;align-items:flex-end;justify-content:space-between;gap:18px;margin-bottom:16px}h2{font-size:clamp(26px,3.2vw,42px);letter-spacing:-.04em;margin:0}h3{margin:0 0 10px;font-size:17px;letter-spacing:-.015em}.note{max-width:900px;color:var(--muted);margin:0 0 18px}.grid{display:grid;gap:16px}.grid.kpi{grid-template-columns:repeat(auto-fit,minmax(190px,1fr))}.grid.two{grid-template-columns:repeat(auto-fit,minmax(min(520px,100%),1fr))}.grid.three{grid-template-columns:repeat(auto-fit,minmax(280px,1fr))}.card{background:linear-gradient(180deg,rgba(42,32,48,.94),rgba(29,22,33,.96));border:1px solid rgba(255,255,255,.078);border-radius:20px;box-shadow:0 20px 54px var(--shadow);padding:18px;min-width:0}.brief-card{position:relative;overflow:hidden}.brief-card:before{content:"";position:absolute;inset:0 0 auto;height:3px;background:linear-gradient(90deg,var(--accent),var(--orange),transparent)}.brief-title{font-size:21px;font-weight:850;letter-spacing:-.025em}.brief-diagnosis{color:var(--muted);margin:8px 0 14px}.metric-pair{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:12px 0}.metric-box{border:1px solid rgba(255,255,255,.07);border-radius:14px;padding:10px;background:rgba(0,0,0,.12)}.metric-box b{display:block;font-size:20px;letter-spacing:-.03em}.metric-box span{display:block;color:var(--dim);font:800 10px var(--mono);letter-spacing:.08em;text-transform:uppercase}.rule{border-left:3px solid var(--accent);padding-left:10px;color:#ecd9bd}.value{font-size:clamp(30px,4vw,48px);font-weight:900;letter-spacing:-.055em;line-height:1}.label{color:var(--muted);font-size:13px;margin-top:7px}.sub{color:var(--dim);font:800 11px var(--mono);margin-top:6px}.controls{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:14px}label.control{display:grid;gap:5px;color:var(--dim);font:800 11px var(--mono);letter-spacing:.08em;text-transform:uppercase}select,input[type=search]{appearance:none;border:1px solid var(--line);background:#17121a;color:var(--ink);border-radius:12px;padding:10px 12px;min-width:170px;font:600 14px var(--sans)}input[type=search]{min-width:min(420px,92vw)}button{border:1px solid var(--line);background:#1b151f;color:var(--ink);border-radius:12px;padding:10px 12px;cursor:pointer;font-weight:800}button:hover,button:focus{border-color:var(--accent);outline:none}.table-wrap{overflow:auto;border:1px solid rgba(255,255,255,.06);border-radius:14px;background:rgba(0,0,0,.14)}table{width:100%;border-collapse:collapse;min-width:760px}th,td{padding:9px 10px;border-bottom:1px solid rgba(255,255,255,.06);text-align:left;vertical-align:top;font-size:13px}th{position:sticky;top:0;background:#211925;color:var(--muted);font:900 11px/1.2 var(--mono);letter-spacing:.08em;text-transform:uppercase;z-index:1}tr:hover td{background:rgba(255,255,255,.025)}.num{font-family:var(--mono);font-variant-numeric:tabular-nums}.small{color:var(--dim);font-size:12px}.chain{display:grid;gap:12px}.chain-step{display:grid;grid-template-columns:170px 1fr;gap:12px;border:1px solid rgba(255,255,255,.07);border-radius:16px;padding:12px;background:rgba(0,0,0,.12)}.chain-step strong{font-size:15px}.chart{width:100%;min-height:320px;border:1px solid rgba(255,255,255,.06);border-radius:16px;overflow:hidden;background:linear-gradient(180deg,rgba(255,255,255,.035),rgba(255,255,255,.012))}.chart svg{display:block;width:100%;height:auto}.split{display:grid;grid-template-columns:minmax(320px,.9fr) minmax(480px,1.1fr);gap:16px}.issue-list{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}.inflection{display:grid;grid-template-columns:70px 140px 1fr;gap:10px;border-top:1px solid rgba(255,255,255,.07);padding:12px 0}.inflection:first-child{border-top:0}.inflection .floor{font:900 18px var(--mono);color:var(--accent)}.inflection .kind{font-weight:850}.room-dot{width:16px;height:16px;border-radius:5px;border:1px solid rgba(255,255,255,.18);display:inline-block}.bar-list{display:grid;gap:9px}.bar-row{display:grid;grid-template-columns:minmax(140px,1fr) minmax(130px,2fr) 58px;gap:10px;align-items:center;color:var(--muted);font-size:13px}.bar-track{height:9px;background:#120f14;border-radius:999px;overflow:hidden;box-shadow:inset 0 0 0 1px rgba(255,255,255,.05)}.bar-fill{height:100%;width:0;background:linear-gradient(90deg,var(--accent),var(--orange));border-radius:inherit}.appendix details{border:1px solid rgba(255,255,255,.075);border-radius:16px;background:rgba(0,0,0,.10);padding:12px;margin:10px 0}.appendix summary{cursor:pointer;font-weight:850;color:var(--ink)}footer{color:var(--dim);border-top:1px solid rgba(255,255,255,.06);padding:28px clamp(18px,4vw,64px)}@media(max-width:900px){.split,.chain-step,.inflection{grid-template-columns:1fr}.metric-pair{grid-template-columns:1fr}h1{letter-spacing:-.045em}}@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}*{animation:none!important;transition:none!important}}
</style>
</head>
<body>
<header class="hero">
  <div class="eyebrow">Local STS2 coaching brief · choice impact, not just telemetry</div>
  <h1>What your choices appear to be doing to your runs</h1>
  <p>A local coaching brief generated from your run-history files. It ranks the decision patterns that separate wins from losses, then shows the exact floors where those choices compounded. “Impact” here means observed association, not oracle-grade causality — the Spire remains coy, as roguelikes traditionally are.</p>
  <div class="receipt" id="receipt"></div>
</header>
<nav><a href="#briefing">Briefing</a><a href="#last-run">Last Run</a><a href="#wiki">Wiki Context</a><a href="#leverage">Leverage</a><a href="#chains">Decision Chains</a><a href="#autopsy">Autopsy Lab</a><a href="#choices">Choice Impact</a><a href="#deaths">Death Clusters</a><a href="#appendix">Evidence</a></nav>
<main>
<section id="briefing"><div class="section-head"><h2>Briefing</h2></div><p class="note">Start here. These are the highest-leverage leaks visible in the save data, with rules that can be used in the next run.</p><div class="grid kpi" id="briefCards"></div><div class="card" style="margin-top:16px"><h3>Next-run protocol</h3><ol id="protocol" class="note" style="margin-bottom:0"></ol></div></section>
<section id="last-run"><div class="section-head"><h2>Last run: advice replay</h2></div><p class="note">This panel replays the newest run through the coaching rules and asks what would probably change if you actually followed them. It is a constrained counterfactual, not a parallel-universe victory lap.</p><div class="grid two"><div class="card"><h3>Observed last run</h3><div id="lastRunSummary"></div></div><div class="card"><h3>If you took the advice</h3><div id="lastRunProjection"></div></div></div><div class="card" style="margin-top:16px"><h3>Advice replay</h3><div id="lastRunAdvice" class="chain"></div></div><div class="card" style="margin-top:16px"><h3>Critical floors: observed → advice delta</h3><div id="lastRunFloors"></div></div></section>
<section id="wiki"><div class="section-head"><h2>Wiki cache context</h2></div><p class="note">The local STS2 wiki cache is now joined to the save IDs: enemy deaths, potion usage/inventory, and relic ownership are resolved to names, effects, and source links where the cache can identify them.</p><div class="grid kpi" id="wikiCards"></div><div class="grid two" style="margin-top:16px"><div class="card"><h3>Last-run enemy and inventory context</h3><div id="lastRunWiki"></div></div><div class="card"><h3>Wiki sources</h3><div id="wikiSources"></div></div></div><div class="grid two" style="margin-top:16px"><div class="card"><h3>Observed enemies</h3><div class="table-wrap"><table id="wikiEnemyTable"></table></div></div><div class="card"><h3>Observed potions</h3><div class="table-wrap"><table id="wikiPotionTable"></table></div></div></div><div class="card" style="margin-top:16px"><h3>Observed relics</h3><div class="table-wrap"><table id="wikiRelicTable"></table></div></div><details class="card" style="margin-top:16px"><summary>All cached enemies / potions / relics</summary><div class="grid two" style="margin-top:12px"><div><h3>All enemies</h3><div class="table-wrap"><table id="allEnemyTable"></table></div></div><div><h3>All potions</h3><div class="table-wrap"><table id="allPotionTable"></table></div></div></div><h3>All relics</h3><div class="table-wrap"><table id="allRelicTable"></table></div></details></section>
<section id="leverage"><div class="section-head"><h2>Leverage points</h2></div><p class="note">Not all stats are equally actionable. These gaps point to choices you can change. Every row links a visible gap to a concrete play rule.</p><div class="card"><div class="table-wrap"><table id="leverageTable"></table></div></div><div class="grid two" style="margin-top:16px"><div class="card"><h3>Shop spend / depth buckets</h3><div class="table-wrap"><table id="shopBinTable"></table></div></div><div class="card"><h3>Removal / starter residue buckets</h3><div class="table-wrap"><table id="removalBinTable"></table></div></div></div><div class="card" style="margin-top:16px"><h3>First elite readiness buckets</h3><div class="grid two"><div><h3>By floor timing</h3><div class="table-wrap"><table id="eliteFloorBinTable"></table></div></div><div><h3>By entry HP</h3><div class="table-wrap"><table id="eliteHpBinTable"></table></div></div></div></div></section>
<section id="chains"><div class="section-head"><h2>Decision chains</h2></div><p class="note">Choices compound. Follow each chain from trigger → resource signal → terminal symptom. This is the layer the old dashboard was missing.</p><div class="grid two"><div class="card"><h3 id="potionChainTitle"></h3><div id="potionChain" class="chain"></div></div><div class="card"><h3 id="goldChainTitle"></h3><div id="goldChain" class="chain"></div></div></div><div class="grid two" style="margin-top:16px"><div class="card"><h3 id="restChainTitle"></h3><div id="restChain" class="chain"></div></div><div class="card"><h3 id="eliteChainTitle"></h3><div id="eliteChain" class="chain"></div></div></div><div class="grid two" style="margin-top:16px"><div class="card"><h3>Worst high-gold / low-spend examples</h3><p class="small">Showing the first dozen; the full shop ledger lives in Evidence.</p><div class="table-wrap"><table id="goldChainTable"></table></div></div><div class="card"><h3>Largest damage → forced rest examples</h3><p class="small">Showing the first dozen; the full rest ledger lives in Evidence.</p><div class="table-wrap"><table id="restChainTable"></table></div></div></div></section>
<section id="autopsy"><div class="section-head"><h2>Run Autopsy Lab</h2></div><p class="note">Pick a run and inspect only the floors that probably changed its trajectory. Full ledgers are still below, but they no longer get to pretend they are the point.</p><div class="controls"><label class="control">Run<select id="runSelect"></select></label><button id="latestLoss">Latest loss</button><button id="potionDeath">Latest potion-held death</button><button id="highestGoldLoss">Highest unspent-gold loss</button><button id="earlyEliteDeath">Early elite death</button></div><div class="split"><div class="card"><h3>Verdict</h3><div id="autopsyVerdict"></div></div><div class="card"><h3>Resource stress curve</h3><div id="chart" class="chart"></div><p class="small">Green: HP %. Gold: amber line. Red bars: damage. Tags mark selected inflection points.</p></div></div><div class="card" style="margin-top:16px"><h3>Inflection points</h3><div id="inflections"></div></div><details class="card" style="margin-top:16px"><summary>Full floor ledger for selected run</summary><div class="table-wrap" style="margin-top:12px"><table id="floorTable"></table></div></details></section>
<section id="choices"><div class="section-head"><h2>Offer-relative choice impact</h2></div><p class="note">When the save file tells us what was offered, we compare picked vs skipped outcomes for that same option. This is the closest thing here to “what happened when I chose X instead of passing it.” Thin samples are marked; do not build a religion out of n=2.</p><div class="controls"><label class="control">Category<select id="choiceCategory"><option value="all">All</option><option value="card">Cards</option><option value="relic">Relics</option><option value="ancient">Ancient</option><option value="potion">Potions</option></select></label><label class="control">Search<input id="choiceSearch" type="search" placeholder="card, relic, potion…"></label></div><div class="card"><div class="table-wrap"><table id="choiceImpactTable"></table></div></div><div class="card" style="margin-top:16px"><h3>Event associations</h3><p class="small">Events usually record the chosen option but not every skipped alternative, so these are depth associations, weaker than offer-relative rows.</p><div class="table-wrap"><table id="eventAssocTable"></table></div></div></section>
<section id="deaths"><div class="section-head"><h2>Death clusters & failure modes</h2></div><p class="note">Repeated deaths are not just enemies. They are patterns: entry state, potion behavior, path pressure, and the prior three floors.</p><div class="card"><div class="table-wrap"><table id="deathClusterTable"></table></div></div><div class="card" style="margin-top:16px"><h3>Potion-held deaths</h3><div class="table-wrap"><table id="potionDeathTable"></table></div></div></section>
<section id="appendix" class="appendix"><div class="section-head"><h2>Evidence appendix</h2></div><p class="note">Raw tables remain available for verification, but they are not the main story. The receipts are here when you want to audit a claim.</p><details open><summary>Raw run ledger</summary><div class="table-wrap" style="margin-top:12px"><table id="runTable"></table></div></details><details><summary>Shop records</summary><div class="table-wrap" style="margin-top:12px"><table id="shopTable"></table></div></details><details><summary>Rest records</summary><div class="table-wrap" style="margin-top:12px"><table id="restTable"></table></div></details><details><summary>Mutation records</summary><div class="table-wrap" style="margin-top:12px"><table id="mutationTable"></table></div></details></section>
</main><footer>Generated locally from run-history files. No saves were modified. <a href="data.json">Download data.json</a>.</footer>
<script id="payload" type="application/json">__DATA__</script>
<script>
const DATA=JSON.parse(document.getElementById('payload').textContent);const A=DATA.analysis;const $=s=>document.querySelector(s);const fmt=(v,d=0)=>v===null||v===undefined||Number.isNaN(v)?'—':(typeof v==='number'?v.toLocaleString(undefined,{maximumFractionDigits:d}):String(v));const esc=v=>String(v??'—').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));const display=id=>String(id??'—').replace(/\.title$/,'').replace(/_/g,' ').replace(/\./g,' · ').toLowerCase().replace(/\b\w/g,m=>m.toUpperCase());const badge=(x)=>`<span class="badge ${esc(x)}">${esc(x)}</span>`;const sev=x=>`<span class="badge ${esc(x)}">${esc(x)}</span>`;function list(xs,limit=5){if(!xs||!xs.length)return'<span class="small">—</span>';return xs.slice(0,limit).map(x=>`<span class="badge">${esc(display(x))}</span>`).join('')+(xs.length>limit?`<span class="small">+${xs.length-limit}</span>`:'')}function table(el,rows,cols,limit=120){const t=typeof el==='string'?$(el):el;const rs=(rows||[]).slice(0,limit);t.innerHTML='<thead><tr>'+cols.map(c=>`<th>${esc(c.label)}</th>`).join('')+'</tr></thead><tbody>'+rs.map(r=>'<tr>'+cols.map(c=>{let v=typeof c.value==='function'?c.value(r):r[c.key];if(Array.isArray(v))v=list(v,c.limit||5);else if(c.html)v=v;else v=esc(v);return`<td class="${c.num?'num':''}">${v}</td>`}).join('')+'</tr>').join('')+'</tbody>'}function run(id){return DATA.runs.find(r=>r.id===id)}function autopsy(id){return A.autopsies.find(r=>r.run_id===id)}function receipt(){const s=DATA.summary;$('#receipt').innerHTML=[`${s.run_count} runs`,`${s.date_range[0]} → ${s.date_range[1]}`,`${s.win_rate_ex_abandon}% win rate ex-abandon`,`${A.decision_chains.potion_chain.held_losses}/${A.decision_chains.potion_chain.losses} losses held potions`,`<a href="data.json">data.json</a>`].map(x=>`<span class="pill">${x}</span>`).join('')}function brief(){ $('#briefCards').innerHTML=A.leverage_points.map(p=>`<div class="card brief-card"><div class="brief-title">${esc(p.title)}</div><p class="brief-diagnosis">${esc(p.diagnosis)}</p><div class="metric-pair"><div class="metric-box"><span>Wins</span><b>${esc(p.wins)}</b></div><div class="metric-box"><span>Losses</span><b>${esc(p.losses)}</b></div></div><p><span class="badge ${p.severity}">${esc(p.gap)}</span> <span class="badge">${esc(p.evidence)}</span></p><p class="rule">${esc(p.rule)}</p></div>`).join('');$('#protocol').innerHTML=A.next_run_protocol.map(x=>`<li>${esc(x)}</li>`).join('')}
function lastRun(){const L=A.last_run;if(!L){$('#lastRunSummary').innerHTML='<p class="small">No last-run analysis available.</p>';return}const s=L.summary||{};const issueBadges=(L.issues||[]).map(i=>`<span class="badge ${esc(i.severity)}" title="${esc(i.evidence)}">${esc(i.label)}</span>`).join('')||'<span class="small">No macro issue flagged.</span>';$('#lastRunSummary').innerHTML=`<p>${badge(s.outcome)} <span class="badge">A${esc(s.ascension)}</span> <span class="badge">F${esc(s.floors)}</span></p><h3>${esc(L.headline)}</h3><p class="small">death: ${esc(s.death)} · seed ${esc(s.seed)}</p><p>${esc(L.verdict)}</p><div class="issue-list">${issueBadges}</div><div class="grid two" style="margin-top:14px">${Object.entries(L.key_metrics||{}).map(([k,v])=>`<div class="metric-box"><span>${esc(k.replaceAll('_',' '))}</span><b>${fmt(v,2)}</b></div>`).join('')}</div>`;$('#lastRunProjection').innerHTML=`<h3>${esc(L.projection)}</h3><p class="small">${esc(L.caveat)}</p>`;$('#lastRunAdvice').innerHTML=(L.interventions||[]).map((x,i)=>`<div class="chain-step"><strong>${i+1}. ${esc(x.title)}<br>${sev(x.confidence)}</strong><div><div><b>Trigger:</b> ${esc(x.trigger)}</div><p><b>Advice:</b> ${esc(x.advice)}</p><p class="rule"><b>If taken:</b> ${esc(x.if_taken)}</p><p class="small"><b>Evidence:</b> ${esc(x.evidence)}</p></div></div>`).join('')||'<p class="small">No intervention generated.</p>';$('#lastRunFloors').innerHTML=(L.critical_floors||[]).map(p=>`<div class="inflection"><div class="floor">F${esc(p.floor)}</div><div><div class="kind">${esc(p.kind)}</div>${sev(p.severity)}</div><div><div><b>Observed:</b> ${esc(p.observed)}</div><div class="small"><b>If advice applied:</b> ${esc(p.if_advice)}</div></div></div>`).join('')||'<p class="small">No critical floors flagged.</p>'}
function wikiContext(){const W=A.wiki_context||{};if(!W.available){$('#wikiCards').innerHTML='<div class="card"><h3>Wiki cache unavailable</h3><p class="small">'+esc(W.note||'No cache found.')+'</p></div>';return}const counts=W.counts||{};$('#wikiCards').innerHTML=[['Enemies',counts.enemies],['Potions',counts.potions],['Relics',counts.relics],['Observed enemy deaths',(W.observed?.enemies||[]).length],['Observed potions',(W.observed?.potions||[]).length],['Observed relics',(W.observed?.relics||[]).length]].map(([k,v])=>`<div class="card"><div class="metric-box"><span>${esc(k)}</span><b>${fmt(v)}</b></div></div>`).join('');const link=r=>r.url?`<a href="${esc(r.url)}" target="_blank" rel="noreferrer">${esc(r.name)}</a>`:esc(r.name);const cols=[{label:'Name',value:r=>link(r),html:true},{label:'Raw save ID',key:'raw_id'},{label:'Count',key:'count',num:true},{label:'Kind/rarity',value:r=>r.kind||r.rarity||'—'},{label:'Effect/context',value:r=>r.effect||'—'},{label:'Resolved',value:r=>r.resolved?'yes':'no'}];table('#wikiEnemyTable',W.observed?.enemies||[],cols,120);table('#wikiPotionTable',W.observed?.potions||[],cols,120);table('#wikiRelicTable',W.observed?.relics||[],cols,160);const allCols=[{label:'Name',value:r=>link(r),html:true},{label:'Kind/rarity',value:r=>r.kind||r.rarity||'—'},{label:'Character',key:'character'},{label:'Effect/context',value:r=>r.effect||'—'},{label:'Tags',value:r=>r.tags||[]}];table('#allEnemyTable',W.all?.enemies||[],allCols,200);table('#allPotionTable',W.all?.potions||[],allCols,120);table('#allRelicTable',W.all?.relics||[],allCols,350);$('#wikiSources').innerHTML=`<p class="small">Cache generated: ${esc(W.generated_at)}. ${esc(W.source_note||'')}</p>`+(W.sources||[]).map(s=>`<p class="small"><a href="${esc(s.url)}" target="_blank" rel="noreferrer">${esc(s.title||s.key)}</a> · revid ${esc(s.revid)} · ${esc(String(s.sha256||'').slice(0,16))}…</p>`).join('');const L=W.last_run||{};const death=L.death_enemy;const potions=(L.final_potions||[]).slice(0,8);const relics=(L.final_relics||[]).slice(0,16);$('#lastRunWiki').innerHTML=`<p><b>Death enemy:</b> ${death?link(death):'—'} ${death&&death.resolved?'<span class="badge low">wiki-resolved</span>':'<span class="badge medium">unresolved</span>'}</p><p class="small">Final potions</p><div>${potions.length?potions.map(p=>`<span class="badge" title="${esc(p.effect||'')}">${link(p)}</span>`).join(''):'<span class="small">—</span>'}</div><p class="small">Final relics</p><div>${relics.length?relics.map(r=>`<span class="badge" title="${esc(r.effect||'')}">${link(r)}</span>`).join(''):'<span class="small">—</span>'}</div>`}
function leverage(){table('#leverageTable',A.leverage_points,[{label:'#',key:'rank',num:true},{label:'Leverage',key:'title'},{label:'Wins',key:'wins'},{label:'Losses',key:'losses'},{label:'Gap',key:'gap'},{label:'Diagnosis',key:'diagnosis'},{label:'Next rule',key:'rule'}],20);table('#shopBinTable',A.shop_conversion_bins,[{label:'Spend bucket',key:'bucket'},{label:'n',key:'n',num:true},{label:'W/L/A',value:r=>`${r.wins}/${r.losses}/${r.abandons}`,num:true},{label:'Win %',value:r=>`${fmt(r.win_rate,1)}%`,num:true},{label:'Avg depth',key:'avg_depth',num:true},{label:'Avg spend/floor',key:'avg_spend_per_floor',num:true}],10);table('#removalBinTable',A.removal_bins,[{label:'Removal bucket',key:'bucket'},{label:'n',key:'n',num:true},{label:'W/L/A',value:r=>`${r.wins}/${r.losses}/${r.abandons}`,num:true},{label:'Win %',value:r=>`${fmt(r.win_rate,1)}%`,num:true},{label:'Avg depth',key:'avg_depth',num:true},{label:'Starter/player',key:'avg_starter_per_player',num:true}],10);table('#eliteFloorBinTable',A.first_elite_bins.by_floor,[{label:'First elite floor',key:'bucket'},{label:'n',key:'n',num:true},{label:'W/L/A',value:r=>`${r.wins}/${r.losses}/${r.abandons}`,num:true},{label:'Win %',value:r=>`${fmt(r.win_rate,1)}%`,num:true},{label:'Avg depth',key:'avg_depth',num:true},{label:'Avg damage',key:'avg_damage',num:true}],10);table('#eliteHpBinTable',A.first_elite_bins.by_entry_hp,[{label:'Entry HP',key:'bucket'},{label:'n',key:'n',num:true},{label:'W/L/A',value:r=>`${r.wins}/${r.losses}/${r.abandons}`,num:true},{label:'Win %',value:r=>`${fmt(r.win_rate,1)}%`,num:true},{label:'Avg depth',key:'avg_depth',num:true},{label:'Avg damage',key:'avg_damage',num:true}],10)}function chainStep(label,signal,evidence,rule){return`<div class="chain-step"><strong>${esc(label)}</strong><div><div>${esc(signal)}</div><p class="small">${esc(evidence)}</p><p class="rule">${esc(rule)}</p></div></div>`}function chains(){const p=A.decision_chains.potion_chain,g=A.decision_chains.gold_chain,r=A.decision_chains.rest_chain,e=A.decision_chains.elite_chain;$('#potionChainTitle').textContent=p.title;$('#potionChain').innerHTML=chainStep('Trigger','Dangerous fight, elite, boss, or hallway damage while a potion exists',`${p.held_losses}/${p.losses} losses ended with potions held; held-potion deaths averaged ${p.held_avg_final_potions} final potions.`,p.rule)+chainStep('Resource signal',`Held-potion deaths used ${p.held_potions_per_floor} potions/floor vs ${p.empty_potions_per_floor} in empty-belt deaths.`,'Not proof that a potion would save every death; proof that the resource is often late.', 'Spend potions before they become decorative intent.');$('#goldChainTitle').textContent=g.title;$('#goldChain').innerHTML=chainStep('Trigger','Shop reached with meaningful gold',`${g.high_gold_low_spend_count} shops flagged high-gold / low-spend.`,g.rule)+chainStep('Symptom','Run later carries starter residue, unspent gold, or insufficient boss/elite power','Shop inventory is unknown, so this is an opportunity-cost flag, not a guilty verdict.','Treat shop skips as decisions that require a reason.');$('#restChainTitle').textContent=r.title;$('#restChain').innerHTML=chainStep('Trigger','Previous fight deals large damage',`${r.rows.length} forced-rest examples after ≥25 previous-node damage.`,r.rule)+chainStep('Symptom','Healing consumes rest-site equity','Wins often heal too; the question is whether previous damage forced the heal.','Review the floor before the heal, not only the heal itself.');$('#eliteChainTitle').textContent=e.title;$('#eliteChain').innerHTML=chainStep('Trigger','First elite timing / HP / potion readiness',`${e.rows.length} first-elite records. Floor ≤6 and entry HP <75% are danger signs in this sample.`,e.rule)+chainStep('Symptom','Elite damage becomes death or future campfire debt','Elite count alone is not the problem; unprepared elite timing is.','Ask “what is my elite plan?” before clicking the node.');table('#goldChainTable',g.rows,[{label:'Date',key:'date'},{label:'Run',key:'run_id'},{label:'Result',value:r=>badge(r.outcome),html:true},{label:'F',key:'floor',num:true},{label:'Entry',key:'entry_gold',num:true},{label:'Spent',key:'spent',num:true},{label:'After',key:'after_gold',num:true},{label:'Later death',key:'later_death'},{label:'Final gold',key:'final_gold',num:true},{label:'Starter/player',key:'starter_per_player',num:true}],12);table('#restChainTable',r.rows,[{label:'Date',key:'date'},{label:'Run',key:'run_id'},{label:'Result',value:r=>badge(r.outcome),html:true},{label:'F',key:'floor',num:true},{label:'Prev dmg',key:'damage_previous_node',num:true},{label:'Choices',key:'choices'},{label:'Upgrades',key:'upgraded_cards'},{label:'Later death',key:'later_death'}],12)}let selectedRun=null;function initAutopsy(){const sel=$('#runSelect');sel.innerHTML=DATA.runs.slice().reverse().map(r=>`<option value="${esc(r.id)}">${esc(r.date)} · ${r.outcome.toUpperCase()} · A${esc(r.ascension)} · ${esc(r.party)} · F${r.floors}</option>`).join('');selectedRun=DATA.runs[DATA.runs.length-1]?.id;sel.value=selectedRun;sel.addEventListener('change',e=>{selectedRun=e.target.value;renderAutopsy()});$('#latestLoss').onclick=()=>pick(DATA.runs.slice().reverse().find(r=>r.outcome==='loss'));$('#potionDeath').onclick=()=>{const d=DATA.tables.potion_missed_saves.slice().reverse()[0];pick(d&&run(d.run_id))};$('#highestGoldLoss').onclick=()=>pick(DATA.runs.filter(r=>r.outcome==='loss').sort((a,b)=>(b.nodes.at(-1)?.summary?.current_gold||0)-(a.nodes.at(-1)?.summary?.current_gold||0))[0]);$('#earlyEliteDeath').onclick=()=>pick(DATA.runs.slice().reverse().find(r=>r.outcome==='loss'&&r.first_elite&&r.first_elite.floor<=6));renderAutopsy()}function pick(r){if(!r)return;selectedRun=r.id;$('#runSelect').value=r.id;renderAutopsy()}function chart(r,a){const nodes=r.nodes||[];if(!nodes.length){$('#chart').innerHTML='<p class="small">No nodes.</p>';return}const W=960,H=330,L=48,R=24,T=22,B=46,maxF=Math.max(...nodes.map(n=>n.floor),1),maxG=Math.max(1,...nodes.map(n=>n.summary.current_gold||0)),maxD=Math.max(1,...nodes.map(n=>n.summary.damage_taken||0));const x=f=>L+(f-1)/(Math.max(1,maxF-1))*(W-L-R),yhp=p=>T+(1-(p||0))*(H-T-B),yg=g=>T+(1-g/maxG)*(H-T-B);const hp=nodes.map((n,i)=>`${i?'L':'M'}${x(n.floor).toFixed(1)},${yhp(n.summary.hp_pct).toFixed(1)}`).join(' '),gold=nodes.map((n,i)=>`${i?'L':'M'}${x(n.floor).toFixed(1)},${yg(n.summary.current_gold).toFixed(1)}`).join(' ');const bars=nodes.map(n=>{const h=(n.summary.damage_taken||0)/maxD*62;return`<rect x="${x(n.floor)-3}" y="${H-B-h}" width="6" height="${h}" fill="rgba(242,118,122,.42)" rx="2"><title>F${n.floor}: ${n.summary.damage_taken} damage</title></rect>`}).join('');const tags=(a.inflections||[]).map(p=>`<g><line x1="${x(p.floor)}" x2="${x(p.floor)}" y1="${T}" y2="${H-B}" stroke="rgba(246,179,82,.26)"/><text x="${x(p.floor)+4}" y="${T+14}" fill="#f6b352" font-size="10">${esc(p.kind).slice(0,14)}</text></g>`).join('');$('#chart').innerHTML=`<svg viewBox="0 0 ${W} ${H}">${[0,.25,.5,.75,1].map(p=>`<line x1="${L}" x2="${W-R}" y1="${yhp(p)}" y2="${yhp(p)}" stroke="rgba(255,255,255,.06)"/><text x="10" y="${yhp(p)+4}" fill="#827686" font-size="11">${Math.round(p*100)}%</text>`).join('')}<line x1="${L}" x2="${W-R}" y1="${H-B}" y2="${H-B}" stroke="rgba(255,255,255,.16)"/>${bars}<path d="${gold}" fill="none" stroke="var(--accent)" stroke-width="3" opacity=".9"/><path d="${hp}" fill="none" stroke="var(--green)" stroke-width="4"/>${nodes.map(n=>`<circle cx="${x(n.floor)}" cy="${yhp(n.summary.hp_pct)}" r="3" fill="var(--green)"><title>F${n.floor}: HP ${fmt((n.summary.hp_pct||0)*100,1)}%, gold ${fmt(n.summary.current_gold)}, damage ${fmt(n.summary.damage_taken)}</title></circle>`).join('')}${tags}<text x="${L}" y="${H-14}" fill="#827686" font-size="12">Floor</text><text x="${W-R-96}" y="${H-14}" fill="#827686" font-size="12">Gold max ${fmt(maxG)}</text></svg>`}function renderAutopsy(){const r=run(selectedRun),a=autopsy(selectedRun);if(!r||!a)return;$('#autopsyVerdict').innerHTML=`<p>${badge(a.outcome)} <span class="badge">A${esc(a.ascension)}</span> <span class="badge">F${esc(a.floors)}</span></p><h3>${esc(a.verdict)}</h3><p class="small">${esc(a.date)} · ${esc(a.party)} · death: ${esc(a.death)} · seed ${esc(a.seed)}</p><div class="issue-list">${a.issues.map(i=>`<span class="badge ${i.severity}" title="${esc(i.evidence)}">${esc(i.label)}</span>`).join('')||'<span class="small">No macro issue flagged.</span>'}</div><div class="grid two" style="margin-top:14px">${Object.entries(a.key_metrics).map(([k,v])=>`<div class="metric-box"><span>${esc(k.replaceAll('_',' '))}</span><b>${fmt(v,2)}</b></div>`).join('')}</div>`;chart(r,a);$('#inflections').innerHTML=(a.inflections||[]).map(p=>`<div class="inflection"><div class="floor">F${esc(p.floor)}</div><div><div class="kind">${esc(p.kind)}</div>${sev(p.severity)}</div><div><div><b>State:</b> ${esc(p.state)}</div><div><b>Choice/action:</b> ${esc(p.choice)}</div><div><b>Immediate result:</b> ${esc(p.result)}</div><div class="small"><b>Why it matters:</b> ${esc(p.why)}</div></div></div>`).join('')||'<p class="small">No inflection points generated.</p>';table('#floorTable',r.nodes,[{label:'F',key:'floor',num:true},{label:'Act',key:'act',num:true},{label:'Room',key:'room_label'},{label:'HP%',value:n=>`${fmt((n.summary.hp_pct||0)*100,1)}%`,num:true},{label:'Damage',value:n=>n.summary.damage_taken,num:true},{label:'Heal',value:n=>n.summary.hp_healed,num:true},{label:'Gold',value:n=>n.summary.current_gold,num:true},{label:'Spent',value:n=>n.summary.gold_spent,num:true},{label:'Notable',value:n=>{const it=n.items||{},parts=[];['potion_used','bought_potions','bought_relics','cards_removed','upgraded_cards','event_choices','ancient_choices'].forEach(k=>{if(it[k]?.length)parts.push(`<span class="badge">${k.replaceAll('_',' ')}: ${it[k].slice(0,3).map(display).join(', ')}</span>`)});return parts.join('')||'<span class="small">—</span>'},html:true}],90)}function choiceImpact(){let cat='all',q='';function render(){let rows=A.choice_lifts[cat]||[];if(q)rows=rows.filter(r=>(r.display+' '+r.id).toLowerCase().includes(q));table('#choiceImpactTable',rows,[{label:'Kind',key:'category'},{label:'Option',key:'display'},{label:'Confidence',value:r=>`<span class="badge ${r.confidence==='anecdote'?'low':r.confidence==='thin'?'medium':'high'}">${esc(r.confidence)}</span>`,html:true},{label:'Offered',key:'offered_n',num:true},{label:'Picked / skipped',value:r=>`${r.picked_n}/${r.skipped_n}`,num:true},{label:'Pick win%',value:r=>r.picked_win_rate==null?'—':`${fmt(r.picked_win_rate,1)}%`,num:true},{label:'Skip win%',value:r=>r.skipped_win_rate==null?'—':`${fmt(r.skipped_win_rate,1)}%`,num:true},{label:'Win lift',value:r=>r.win_lift==null?'—':`${fmt(r.win_lift,1)} pp`,num:true},{label:'Depth lift',value:r=>r.depth_lift==null?'—':fmt(r.depth_lift,1),num:true},{label:'Examples',value:r=>(r.examples||[]).map(e=>`${e.date} F${e.floor} ${e.outcome}`).join('; ')}],80)}$('#choiceCategory').onchange=e=>{cat=e.target.value;render()};$('#choiceSearch').oninput=e=>{q=e.target.value.toLowerCase();render()};render();table('#eventAssocTable',A.event_associations,[{label:'Event option',key:'display'},{label:'n',key:'n',num:true},{label:'W/L/A',value:r=>`${r.wins}/${r.losses}/${r.abandons}`,num:true},{label:'Win%',value:r=>r.win_rate==null?'—':`${fmt(r.win_rate,1)}%`,num:true},{label:'Avg final floor',key:'avg_final_floor',num:true},{label:'Avg after choice',key:'avg_depth_after',num:true},{label:'Common variables',key:'common_variables'}],40)}function deaths(){table('#deathClusterTable',A.death_clusters,[{label:'Death / fight',key:'display'},{label:'Losses',key:'losses',num:true},{label:'Avg floor',key:'avg_floor',num:true},{label:'Held potions',value:r=>`${r.held_potion_deaths}/${r.losses} (${fmt(r.held_rate,1)}%)`,num:true},{label:'Common party',key:'common_party'},{label:'Common prelude',key:'common_prelude'},{label:'Review rule',key:'review_rule'}],80);table('#potionDeathTable',DATA.tables.potion_missed_saves,[{label:'Date',key:'date'},{label:'Run',key:'run_id'},{label:'A',key:'ascension',num:true},{label:'Party',key:'party'},{label:'F',key:'floor',num:true},{label:'Death',key:'death_display'},{label:'Held',key:'final_potions'},{label:'Used',key:'potions_used',num:true},{label:'Final gold',key:'final_gold',num:true}],80)}function appendix(){table('#runTable',DATA.runs.slice().reverse(),[{label:'Date',key:'date'},{label:'Run',key:'id'},{label:'Result',value:r=>badge(r.outcome),html:true},{label:'A',key:'ascension',num:true},{label:'F',key:'floors',num:true},{label:'Party',key:'party'},{label:'Death',key:'death_display'},{label:'Potions/f',value:r=>fmt((r.totals.potion_used||0)/Math.max(1,r.floors),3),num:true},{label:'Gold/f',value:r=>fmt((r.totals.gold_spent||0)/Math.max(1,r.floors),2),num:true},{label:'Seed',key:'seed'}],200);table('#shopTable',DATA.tables.shop_records,[{label:'Date',key:'date'},{label:'Run',key:'run_id'},{label:'Result',value:r=>badge(r.outcome),html:true},{label:'F',key:'floor',num:true},{label:'Entry',key:'entry_gold',num:true},{label:'Spent',key:'spent',num:true},{label:'After',key:'after_gold',num:true},{label:'Relics',key:'bought_relics'},{label:'Potions',key:'bought_potions'},{label:'Removed',key:'cards_removed'},{label:'Flag',value:r=>r.high_gold_low_spend?'high gold / low spend':''}],160);table('#restTable',DATA.tables.rest_records,[{label:'Date',key:'date'},{label:'Run',key:'run_id'},{label:'Result',value:r=>badge(r.outcome),html:true},{label:'F',key:'floor',num:true},{label:'Choices',key:'choices'},{label:'Upgrades',key:'upgraded_cards'},{label:'Healed',key:'hp_healed',num:true},{label:'Prev dmg',key:'damage_previous_node',num:true},{label:'Tax',value:r=>r.campfire_tax?'yes':'no'}],180);table('#mutationTable',DATA.tables.mutation_records,[{label:'Date',key:'date'},{label:'Run',key:'run_id'},{label:'Result',value:r=>badge(r.outcome),html:true},{label:'F',key:'floor',num:true},{label:'Kind',key:'kind'},{label:'Item',key:'display'},{label:'Original',key:'original_display'},{label:'Enchantment',key:'enchantment_display'}],220)}receipt();brief();lastRun();wikiContext();leverage();chains();initAutopsy();choiceImpact();deaths();appendix();
</script>
</body></html>
'''


def generate_payload(paths: Optional[List[str]], out_dir: Path) -> Dict[str, Any]:
    base = load_base_module(Path(__file__).resolve().parent)
    if paths:
        roots = [Path(p).expanduser() for p in paths]
        loaded = base.load_runs(roots)
        if not loaded:
            raise SystemExit(f"No run files found under: {', '.join(str(p) for p in roots)}")
        parsed = [base.parse_run(path, raw) for path, raw in loaded]
        payload = base.build_payload(parsed, roots)
    else:
        data_path = out_dir / "data.json"
        if data_path.exists():
            payload = json.loads(data_path.read_text(encoding="utf-8"))
            payload.pop("analysis", None)
        else:
            roots = base.discover_roots()
            loaded = base.load_runs(roots)
            if not loaded:
                raise SystemExit("No run files found by discovery")
            parsed = [base.parse_run(path, raw) for path, raw in loaded]
            payload = base.build_payload(parsed, roots)
    payload["analysis"] = build_analysis(payload)
    return payload


def write_deep_site(payload: Dict[str, Any], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    data_json = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False)
    (out_dir / "data.json").write_text(data_json, encoding="utf-8")
    embedded = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c").replace("</", "<\\/")
    html = HTML.replace("__DATA__", embedded)
    (out_dir / "index.html").write_text(html, encoding="utf-8")
    manifest = {
        "kind": "deep-choice-impact-site",
        "generated_at": payload["summary"]["generated_at"],
        "run_count": payload["summary"]["run_count"],
        "outputs": ["index.html", "data.json"],
        "analysis_sections": list(payload["analysis"].keys()),
        "source_roots": payload["summary"].get("source_roots", []),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate deep STS choice-impact coaching website")
    parser.add_argument("--path", action="append", help="Run-history directory or file; can be passed multiple times")
    parser.add_argument("--out", default="/Users/ericfode/.hermes/gateway-scratch/sts-save-forensics")
    args = parser.parse_args()
    out_dir = Path(args.out).expanduser()
    payload = generate_payload(args.path, out_dir)
    write_deep_site(payload, out_dir)
    print(json.dumps({
        "index": str(out_dir / "index.html"),
        "data": str(out_dir / "data.json"),
        "runs": payload["summary"]["run_count"],
        "choice_lifts": len(payload["analysis"]["choice_lifts"]["all"]),
        "death_clusters": len(payload["analysis"]["death_clusters"]),
        "autopsies": len(payload["analysis"]["autopsies"]),
        "leverage_points": len(payload["analysis"]["leverage_points"]),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
