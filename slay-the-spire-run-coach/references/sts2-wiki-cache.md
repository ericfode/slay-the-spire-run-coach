# Slay the Spire 2 Wiki Cache

Generated: `2026-06-03T05:06:26+00:00`

This is a compact, private cache for the `slay-the-spire-run-coach` skill. It is not a full wiki mirror; it preserves the card, relic, potion, enemy, and Rest Site facts most useful for contextualizing local `.run` files.

## Source pages

- [Slay the Spire 2:Relics List](https://slaythespire.wiki.gg/wiki/Slay_the_Spire_2:Relics_List) — pageid `7212`, revid `23479`, sha256 `788ce2aec248194b…`
- [Slay the Spire 2:Potions List](https://slaythespire.wiki.gg/wiki/Slay_the_Spire_2:Potions_List) — pageid `7211`, revid `23484`, sha256 `143231f3a9d3995f…`
- [Slay the Spire 2:Cards List](https://slaythespire.wiki.gg/wiki/Slay_the_Spire_2:Cards_List) — pageid `7218`, revid `23469`, sha256 `876a45edde8d9f05…`
- [Slay the Spire 2:Monsters](https://slaythespire.wiki.gg/wiki/Slay_the_Spire_2:Monsters) — pageid `9311`, revid `30207`, sha256 `7e69931d34603d1f…`
- [Slay the Spire 2:Elites](https://slaythespire.wiki.gg/wiki/Slay_the_Spire_2:Elites) — pageid `9110`, revid `29685`, sha256 `b15a82e264ac47aa…`
- [Slay the Spire 2:Bosses](https://slaythespire.wiki.gg/wiki/Slay_the_Spire_2:Bosses) — pageid `8760`, revid `29740`, sha256 `549e4bc793e63076…`
- [Slay the Spire 2:Rest Sites](https://slaythespire.wiki.gg/wiki/Slay_the_Spire_2:Rest_Sites) — pageid `8458`, revid `30184`, sha256 `7f80cb1665e1afae…`

## Cached counts

- Relics: `293`
- Potions: `63`
- Cards: `577`
- Enemies: `95`

## Rest Site interpretation rule

- By default, a player must choose one available Rest Site option before proceeding.
- Standard Rest Site options are Rest (heal 30% of max HP, rounded down) and Smith (upgrade one card).
- Miniature Tent changes the interpretation: after it is owned, the player may choose any number of Rest Site options instead of exactly one.

**Coaching implication:** If RELIC.MINIATURE_TENT is present from floor F, do not treat subsequent campfire actions as mutually exclusive Rest-vs-Smith opportunity costs. Analyze them as conversion opportunities: did the player actually take all valuable available actions?

## Current notable relic: Miniature Tent

- Rarity / character: `Shop` / `Any`
- Effect: You may choose any number of options at Rest Site.
- Save IDs: `RELIC.MINIATURE_TENT`
- Tags: `campfire_all_options, rest_site`
- Run-coach handling: once this relic appears in a run, campfires are no longer a single-choice budget. Earlier dashboard language such as “forced rest instead of smith” must be scoped to floors before the relic, or rewritten as “did we exploit the all-options campfire?”

## How to use this cache

- For save IDs like `RELIC.MINIATURE_TENT`, look up `references/sts2-wiki-cache.json` → `indexes.relics_by_save_id` → `relics`.
- For save IDs like `QUEEN_BOSS`, look up `references/sts2-wiki-cache.json` → `indexes.enemies_by_save_id` → `enemies`.
- Before making coaching claims about a card, relic, potion, enemy, or campfire action, consult this cache for the actual text and mark unsupported claims as unknown.
- Refresh with `python3 scripts/update_sts2_wiki_cache.py` from the skill directory when STS2 updates.

## Rest Site source excerpts

- The player must choose one of the available options to prepare for higher floors before proceeding. If one of the standard options is unavailable for some reason, it will be greyed out.
- Rest: Heal for 30% of max HP (rounded down).
- Smith: Upgrade a card.
- Dream Catcher adds a card reward screen after Resting (affected by any card reward relics the player possesses).
- Regal Pillow causes Resting to heal for an additional 15 HP.
- Girya: Allows you to "Train" to gain 1 Strength (up to three uses).
- Shovel: Allows you to "Dig" to acquire a random Relic.
- Meat Cleaver: Allows you to "Cook" which removes 2 Cards and gives 9 Max HP. Greyed out if your Deck has less than 2 removable Cards in it.
- In Multiplayer you can choose to "Mend" another player, healing them for 30% of their Max HP.
- Miniature Tent allows for choosing any number of options at a Rest Site instead of being limited to just one.
- Eternal Feather restores 3 health for every five cards in your deck on entering the rest site automatically, without requiring an action.
- After leaving the rest site, Venerable Tea Set will give two additional Energy on the first turn of the next combat.
- Similarly, Venerable Tea Set??? obtained from the Merchant??? event will give one additional Energy on the first turn of the next combat. These two relics stack.
