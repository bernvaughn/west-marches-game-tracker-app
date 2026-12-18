## Round 116: retire with a replacement (2026-12-18)

**U711 Retire an item with a replacement.** As a club admin, I want to retire an item and name its replacement, so that every player's copies become the replacement and nothing is lost. *(items, ledger)*
- The item page has a "Replace with" picker. A confirm step shows the holders, the copies, every place the item sits, and both prices.
- The swap is one for one. Coins do not change, whatever the price difference.
- Each holder gets one ledger entry that names both items. Each player gets one notice.
- The swap runs in one transaction with the retire. If a copy cannot be swapped, nothing changes and the message says why.
- Wish lists, loot parcels, starting equipment, open requests, stalls, shops, quests and goals follow the replacement.
- The app refuses a replacement that is retired, is the same item, is in another club, or cannot take the enchantment.

**A99 Agents propose a retire with a replacement.** As an agent, I want to propose `replace_with` on `propose_item_retire` and in bundles, so that a club admin can approve one retire and swap. *(agent_access, items)*
- Nothing changes until a club admin approves.
- The review page shows the same preview as the item page.
- Undo swaps copies back. A copy sold, given away or used since is skipped and counted.
