## Round 24: stacked item weight per bundle and corrected seed weights (2026-12-10)

**U268 Give stacked items a weight per bundle.** As a club admin, I want to set a weight that covers multiple units for stacked items (e.g., "2 lb per 1,000 ball bearings"), so the SRD weights for ammunition and small gear are accurate. *(items, player_characters, shops, starting_equipment)*
- `Item.weight_hundredth_lb` now means "weight of `weight_units` units" (default 1). Per-unit weight is `weight_hundredth_lb / weight_units`. Total weight for N units is `weight_hundredth_lb * N / weight_units`, computed with exact Fraction math and rounded once at the end.
- Display shows "2 lb per 1,000 ball bearings" where a per-unit weight was shown before. A single ball bearing never shows "0.0 lb"; it shows "<0.01 lb" or the exact fraction.
- Non-stacked items keep `weight_units = 1`.
- Item forms, admin, catalogue (including sort by weight), character sheet, print views, `propose_item` / `propose_item_update`, item lookup in MCP, `describe_mcp`, snapshots, undo, the rename and stacked-conversion code, and seeding all handle it.
- `convert_to_stacked` with a factor: today one old item becomes N units. Keep the total weight the same: set `weight_units` to N where the item had a weight.

**U269 Correct seeded ammunition and gear weights.** As a club admin, I want the seeded stacked items (Arrows, Crossbow Bolts, Firearm Bullets, Sling Bullets, Needles, Caltrops, Ball Bearings, Spikes Iron) to have their correct SRD 5.2 bundle weights, so players carry the right weight. *(items, shops, starting_equipment)*
- Seed values (SRD 5.2): Arrows 1 lb per 20; Crossbow Bolts 1.5 lb per 20; Firearm Bullets 2 lb per 10; Sling Bullets 1.5 lb per 20; Needles 1 lb per 50; Caltrops 2 lb per 20; Ball Bearings 2 lb per 1,000; Spikes Iron 5 lb per 10.
- Extend `seed_item_weights` (dry run by default, `--apply`, `--club` or `--all`). It already fills blanks. Also corrects these stacked items when `weight_units` is 1 and the weight is exactly an old seeded value or a known stand-in for it: Ball Bearings 1.00 or 0.01 lb; Caltrops 1.00 or 0.10; Spikes Iron 5.00; Crossbow Bolts 0.10; Arrows 0.05. Never changes any other value an admin set. The dry run prints old and new. Running twice changes nothing.

**U154 Give items a weight** and **U152 Catch up existing clubs** updated: the catch-up command now also corrects the listed stale stacked-item weights and sets `weight_units`. The "Weight (U154-U156)" summary line now includes U268-U269.

