# Slay the Spire Run Coach

A portable [Hermes Agent](https://hermes-agent.nousresearch.com/docs) skill for analyzing local **Slay the Spire** and **Slay the Spire 2** run-history files and turning them into grounded play-improvement advice.

The package includes a dependency-free Python analyzer that reads local run logs and reports patterns like:

- win/loss/abandon rate;
- common death encounters;
- potion timing and potions held at death;
- gold spent per floor;
- shop/removal usage;
- Strike/Defend cards remaining;
- elite/pathing pressure;
- deck-size and draft signals;
- a short next-run protocol.

It does **not** modify game saves. It only reads JSON-like run-history files.

## Install

### Option A — clone and install

```bash
git clone https://github.com/ericfode/slay-the-spire-run-coach.git
cd slay-the-spire-run-coach
./install.sh
```

### Option B — one-line install

```bash
curl -fsSL https://raw.githubusercontent.com/ericfode/slay-the-spire-run-coach/main/install.sh | bash
```

The installer copies the skill to:

```text
~/.hermes/skills/gaming/slay-the-spire-run-coach
```

If an older copy exists, it is backed up with a timestamp.

## Use with Hermes

Start a fresh Hermes session and say:

```text
Load the slay-the-spire-run-coach skill and analyze my Slay the Spire runs.
```

Or launch Hermes with the skill preloaded:

```bash
hermes -s slay-the-spire-run-coach
```

## Run the analyzer directly

After installation:

```bash
python3 ~/.hermes/skills/gaming/slay-the-spire-run-coach/scripts/analyze_sts_runs.py
```

If auto-discovery misses your saves, pass the folder explicitly:

```bash
python3 ~/.hermes/skills/gaming/slay-the-spire-run-coach/scripts/analyze_sts_runs.py \
  --path "/path/to/runs-or-history"
```

JSON output for automation:

```bash
python3 ~/.hermes/skills/gaming/slay-the-spire-run-coach/scripts/analyze_sts_runs.py --json
```

## Common run-history locations

### Slay the Spire 2 / Steam appid `2868840`

macOS Steam Cloud path often looks like:

```text
~/Library/Application Support/Steam/userdata/<steam-user-id>/2868840/remote/profile1/saves/history/*.run
```

### Slay the Spire 1 / Steam appid `646570`

Common paths include:

```text
~/Library/Application Support/Steam/userdata/<steam-user-id>/646570/remote/runs/**
~/Library/Application Support/SlayTheSpire/runs/**
```

Windows and Linux paths vary; use `--path` when in doubt.

## Privacy

Run files may reveal timestamps, Steam user IDs in file paths, mods/cards/relics, and play habits. They should not contain passwords or payment data, but do not publish raw run logs without checking them first.

This repository contains **no personal run-history data** — only the analyzer, skill, installer, and a synthetic test sample.

## Development smoke test

```bash
python3 -m py_compile slay-the-spire-run-coach/scripts/analyze_sts_runs.py
python3 slay-the-spire-run-coach/scripts/analyze_sts_runs.py --path samples --json > /tmp/sts-report.json
python3 tests/test_analyzer_sample.py
```

## License

MIT.
