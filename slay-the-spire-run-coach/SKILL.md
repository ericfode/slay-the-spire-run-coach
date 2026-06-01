---
name: slay-the-spire-run-coach
description: Use when analyzing local Slay the Spire or Slay the Spire 2 run-history files to produce play-improvement advice from real run logs. Discovers Steam/AppData paths, summarizes wins/losses/pathing/decks/potions/shops, and turns those statistics into coaching hypotheses.
version: 1.0.0
author: Meridian / Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [gaming, slay-the-spire, coaching, analytics, steam]
    related_skills: [minecraft-modpack-server]
---

# Slay the Spire Run Coach

## Overview

Use this skill to inspect a player's local **Slay the Spire** or **Slay the Spire 2** run-history files and produce grounded coaching: potion habits, pathing risk, deck-size tendencies, shop/removal usage, elite timing, common death points, and character/party performance.

The skill includes a portable Python analyzer at `scripts/analyze_sts_runs.py`. It does not need internet access and does not modify game saves. It reads `.run` / `.json` files, prints a statistical summary, and emits coaching notes with evidence.

This is deliberately local and checkable. The Spire is cruel enough without hallucinated statistics.

## When to Use

Use when the user wants to:

- review their Slay the Spire or Slay the Spire 2 runs;
- understand why they are losing;
- compare wins vs losses;
- identify bad habits such as hoarding potions, underusing shops, overpathing elites, or drafting too many speculative cards;
- package a reusable coaching workflow for another player.

Do **not** use when:

- the user wants live in-combat advice from a current game screen;
- the user wants modded card-by-card tier-list advice without run logs;
- the user wants generic beginner tips only. In that case, ask whether they have run-history files first.

## Quick Start

From inside a Hermes session with this skill loaded:

```bash
python3 ~/.hermes/skills/gaming/slay-the-spire-run-coach/scripts/analyze_sts_runs.py
```

If the analyzer cannot discover the files automatically, pass the run-history directory explicitly:

```bash
python3 ~/.hermes/skills/gaming/slay-the-spire-run-coach/scripts/analyze_sts_runs.py \
  --path "$HOME/Library/Application Support/Steam/userdata/<steam-user-id>/2868840/remote/profile1/saves/history"
```

Useful options:

```bash
# Human-readable report
python3 scripts/analyze_sts_runs.py --path /path/to/history

# Machine-readable JSON for a follow-up agent pass
python3 scripts/analyze_sts_runs.py --path /path/to/history --json

# Focus on recent games
python3 scripts/analyze_sts_runs.py --path /path/to/history --recent 20
```

## Default Save Locations

The analyzer searches common local locations automatically.

### Slay the Spire 2 / Steam appid `2868840`

macOS example:

```text
~/Library/Application Support/Steam/userdata/<steam-user-id>/2868840/remote/profile*/saves/history/*.run
```

### Slay the Spire 1 / Steam appid `646570`

Common Steam Cloud pattern:

```text
~/Library/Application Support/Steam/userdata/<steam-user-id>/646570/remote/runs/**
```

Common local app-support pattern on macOS:

```text
~/Library/Application Support/SlayTheSpire/runs/**
```

Windows and Linux users can pass `--path` if auto-discovery misses their install.

## Coaching Procedure

1. **Locate run files.** Prefer auto-discovery first. If it fails, ask the user to locate their Steam userdata directory or export a run-history folder.
2. **Run the analyzer.** Capture the report and, when useful, rerun with `--json` for exact metrics.
3. **Separate wins, losses, and abandons.** Do not compare abandoned floor-2 starts to full losses as if they were equivalent.
4. **Compare normalized metrics.** Especially:
   - potions used per floor;
   - final potions held on death;
   - gold spent per floor;
   - removals per character/player;
   - Strike/Defend cards remaining per character/player;
   - elite count in Act 1 and total elite count;
   - shop count and actual spend;
   - card pick rate and deck size.
5. **Find death clusters.** Common repeated death encounters/floors reveal the danger window.
6. **Turn metrics into hypotheses, not commandments.** Example: “You often die in early Act 2 while holding potions; likely leak is potion timing,” not “always use potions immediately.”
7. **Give a next-run protocol.** Keep it short enough to use during play.

## Interpretation Heuristics

These are starting hypotheses; the actual run data wins.

### Potion leaks

Signs:

- losses have lower potion-use-per-floor than wins;
- several deaths occur while holding potions;
- potion discards are low but final potion inventory is non-empty at death.

Advice:

- In Act 2, spend a potion before a hallway becomes a campfire tax.
- Before elites/bosses, ask which potion is assigned to which failure mode.
- A potion unused at death had no text box, only decorative intent.

### Shop and gold leaks

Signs:

- wins spend much more gold per floor than losses;
- losses reach shops but spend little;
- starter cards remain high late in the run.

Advice:

- Treat shops as conversion points: remove, buy immediate power, or buy fight-saving potions.
- Do not path to a shop with low gold unless the route itself is good.

### Drafting leaks

Signs:

- loss decks have high pick rate but low immediate combat answers;
- many speculative cards appear before frontload/block/draw are solved;
- deck size grows without removals or draw support.

Advice:

- Early Act 1: draft damage/frontload before delicate engines.
- Before Act 2: require an answer to multi-enemy pressure.
- Skip cards that answer neither the next danger window nor a real boss/elite plan.

### Pathing leaks

Signs:

- early elite deaths before the deck has damage/potions;
- low elite count in wins can mean over-avoidance, but repeated early elite deaths mean bad timing;
- too many unknowns without a tactical reason.

Advice:

- Take elites when the deck has earned them.
- Path for optionality: fire/shop/elite branches that let you bail after bad rewards.

## Report Shape

When presenting results, prefer this format:

```markdown
## Data inspected
- Path: ...
- Runs: N
- Date range: ...
- Game/appid: ...

## Main findings
1. Finding with metric evidence.
2. Finding with metric evidence.
3. Finding with metric evidence.

## Next-run protocol
- 3-7 actionable rules.

## Caveats
- Sample size, mods, abandoned runs, missing files, or STS2 schema differences.
```

## Common Pitfalls

1. **Overclaiming from small samples.** Say “likely” or “suggests” unless the pattern is very strong.
2. **Mixing abandoned runs into loss analysis.** Report them separately where possible.
3. **Treating STS1 and STS2 schemas as identical.** They are not. The analyzer is permissive, but some fields may be absent.
4. **Using only final decks.** Final decks tell you what survived, not every decision. Prefer map/floor history when available.
5. **Ignoring held potions on death.** This is often the cleanest behavioral leak because it has almost no theorycraft ambiguity.
6. **Giving card-tier advice without context.** A “good” card can still be a bad pick into the next three floors.

## Verification Checklist

- [ ] Analyzer found real run files or an explicit path was provided.
- [ ] Report includes run count, date range, wins/losses/abandons, and depth distribution.
- [ ] Coaching claims cite metrics from the report.
- [ ] Abandoned runs are separated from ordinary losses.
- [ ] Final advice is short enough to use during the next run.
