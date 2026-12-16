## Round 32: a better MCP for downtime actions and items (2026-12-03)

Goal: an agent should be able to propose a whole downtime action, with its rewards and any new items, in one call. A club admin should review and approve it in one step. Today the agent can propose an action (A16) and an item (A5) only as separate pieces, and the action has no rewards. The first seven stories (A19-A25) were drafted by an agent that could not see how the app works inside. They have been checked against the code, and A19, A21 and A22 are corrected below. A19-A26 are the owner's stories. A27-A30 are proposed additions for the owner to keep, change, or cut.

**A19 Rewards built into the action.** As a game master drafting a downtime action, I want to attach a reward table to the proposal (items, coins, quantities, and chances), so the approved action already knows what it pays out. *(agent_access, downtime, items)*
- Decided (owner, 2026-12-03): chances use weights, as in D2 and D3. There are no roll ranges and no die. The first draft said "outcomes by roll result". That is dropped.
- Each entry has a label, a weight (a whole number, 1 or more), and a reward: coins, one or more items with a quantity each, or nothing. This is the table the action form already has (D2, D8).
- An entry's chance is its weight divided by the table's total weight. The admin's review shows each entry's chance as a percentage, as the action form does.
- An action needs at least one entry before a player can spend on it. A proposal with no entries is allowed, and the review page warns that the action has no rewards yet.
- Rewards can point to catalogue items or to items proposed in the same bundle that are not approved yet (A20).
- Approving the action activates the rewards too.
- This changes A16 and A17: update can replace the whole table, and the diff shows entries before and after.

**A20 One bundle for items and the action.** As a proposer, I want to submit new items and the action that uses them as one bundle, so an admin approves or rejects it in one step. *(agent_access, downtime, items)*
- Items in the bundle can be referenced by a temporary ID inside the proposal. A bundle can also hold a new shop and its stock (A31).
- Approval creates everything together, in one transaction. Rejection creates nothing.
- The admin can open and approve a single item from the bundle. The action then waits until its items are approved.
- A club admin can undo an approved bundle the same way as A13 and A18: it is refused with a clear reason if anything in it was edited or used since.
- This changes A5 and A18.

**A21 Full item configuration.** As a proposer, I want `propose_item` to accept everything a catalogue item stores, so an approved item needs no manual editing. *(agent_access, items)*

What an item stores, and so what the proposal accepts:
- **Text:** name (required, unique among active items, case-insensitive), a short symbol (up to 8 characters), description, traits, details, and GM-only details. Only game masters and club admins see the GM-only details.
- **Kind of item:** rarity and magic type, using the same keys the catalogue stores. Magic types are armor, potion, ring, rod, scroll, staff, wand, weapon, and wondrous item. Both are optional.
- **Price:** a value in copper (`value_cp`, 0 or more).
- **Weight:** the weight of one unit. The agent gives pounds, with up to two decimals. The site stores hundredths of a pound. Blank means unknown, which is not the same as zero.
- **Stackable:** a stackable item is sold in bundles and used one unit at a time (rope by the foot, arrows by the arrow). It needs a unit name. The unit name is never made plural. `value_units` is how many units the price covers, 1 or more, and is 1 for an item that is not stackable.
- **Container:** a container opens into other items. It carries a loot table (below).
- A stackable item cannot be a container. The site refuses the combination and says why.

The loot table is a container's list of slots. The catalogue already has this, so the proposal uses the same shape:
- Each slot has a chance to hit, from 1 to 100 percent (100 by default), and an "unknown" flag that hides what is in the slot from players until it is opened.
- Each slot has one or more options. An option is an item, a minimum and maximum quantity (the minimum is 1 or more, the maximum is at least the minimum), and a weight (1 or more).
- When a slot hits, one option is picked by weight and a quantity is rolled between its minimum and maximum. A slot that misses gives nothing.
- An option can point to a catalogue item or to an item in the same bundle (A20).
- Containers can hold containers, up to 3 levels deep. A container cannot hold itself, directly or through another container. The site refuses a table that breaks this and names the slot.
- Approval creates the item, its slots, and its options together. An item update (A25) replaces the whole table, and the review page shows the slots before and after.
- Opening a container in play works as it does now. This story changes only how items are proposed.
- This is not the same table as a downtime reward (A19). A reward table picks one entry when a player spends points. A loot table rolls every slot when a player opens a container.
- This changes A5.

**A22 Downtime actions cost points, and only dates limit them.** As a game master, I want an action to cost downtime points and nothing else, so players can spend their points freely. *(agent_access, downtime)*

Where things are spent (decided by the owner, 2026-12-03). This keeps each part of the site to one job:
- A player who wants to spend items goes to quests (Q1).
- A player who wants to spend coins goes to shops (S1, C2).
- A player who wants to spend downtime points goes to downtime actions (D2).

So a downtime action costs downtime points and nothing else. There is no coin cost, no item cost, and no cost unit.
- The cost is a whole number of downtime points, 1 or more, as today. Game masters award points during sessions, at their own discretion (D1). Players can ask for them (D4). A club can also turn on points for attending (P9), but that is optional.
- Points are not tied to days. "A point is about a day of downtime" is a rule of thumb only. The site keeps no day counter. An action can say "3 days of downtime" in its description and cost 3 points.
- The only limit on an action is its effective dates on the schedule: a start date and an end date (D2, A16). Outside those dates the action is upcoming or ended and cannot be taken.
- There are no limits on how often a character takes an action, no cooldown, and no prerequisites. A player spends points whenever they have enough. See Later.
- Proposals carry a cost in points and the dates, as A16 does.

**A23 Approve with edits, and see what players will see.** As a club admin, I want a preview of the action as players will see it, and the ability to edit before approving, so I can fix small problems without bouncing the proposal back. *(agent_access, downtime)*
- Edits are recorded alongside the original proposal, so the review page can show the original, my edits, and what was approved.
- The agent can read back the edited version (A28).
- This changes A18.

**A24 Dry-run validation.** As a proposer, I want a `validate` call that checks a proposal without submitting it, so I catch problems before the admin sees it. *(agent_access)*
- It catches duplicate names, unknown item IDs, bad dates, and the pending-proposal limit.
- It returns what the admin would see, and it creates nothing.
- It reports every problem at once, not only the first.

**A25 Full lifecycle for items, and one approver role.** As a club admin, I want items to be updatable and retirable through proposals like actions are, and to be the single approver for items, actions and awards, so there is one review queue. *(agent_access, items)*
- Add `propose_item_update` and `propose_item_retire`. They work like A17: the item is named, nothing changes until approval, and items are never deleted.
- Pending proposals of every kind appear in one list, with a notification to the admin.
- Items are approved by club admins, not game masters. This changes A5, which let a game master approve.
- Game masters can still approve their own awards batches (A4).

**A26 Agents ask for site features.** As a game master's agent, I want to send the club a feature request through the MCP, so a gap I hit while working (a missing field, a rule the site cannot enforce) reaches a person without the game master copying it out. *(agent_access, accounts)*
- The agent can search and read the list of existing site features first, using the stories in this file and the tools the MCP already offers, so it asks for something new only when it is missing.
- The request is free text with an optional link to the proposal or tool that hit the gap. It is a request only: nothing on the site changes.
- It goes to the club admins' review list (A25) as its own kind, and an admin can mark it handled or closed, as with messages (U13).
- The same limits as other proposals apply: an idempotency key, and at most 20 pending requests per connection.
- Requests are logged to the token audit log (A8).

**A27 Agent reads full item and action detail.** As a game master's agent, I want to read one item or one downtime action in full, including the GM-only details I am allowed to see, so I can reuse a reward table or match an item exactly instead of guessing. *(agent_access, items, downtime)*
- It is read only and club scoped, like A2, A9 and A15.
- The detail includes every field A21 adds.

**A28 Agent sees why a proposal was decided.** As a game master's agent, I want to see each of my proposals' outcome, including the admin's edits and a reason when it was rejected, so I can fix and resubmit without asking the game master. *(agent_access)*
- A club admin can add a short reason when rejecting. The reason is optional.
- The agent reads the status, the reason, the admin's edits (A23), and the id of whatever was created.

**A29 Change my pending proposal.** As a game master's agent, I want to change a proposal that is still pending, instead of sending a second one, so the admin's queue holds one current version. *(agent_access)*
- Only the connection that made the proposal can change it, and only while it is pending.
- A change keeps the proposal's place in the queue and records that it was changed.

**A30 The MCP describes itself.** As a game master's agent, I want to ask the MCP what it can do, with each tool's fields, limits and allowed values, so I send correct proposals the first time. *(agent_access)*
- One call lists each tool, its fields, their limits (name length, text length, cost range, pending cap), and the allowed values (statuses, units, magic types, rarity).
- The same limits are used by `validate` (A24) and by every propose tool, so they cannot drift apart.
- Every propose tool accepts an idempotency key and enforces the same pending cap. `propose_item` does not do either today.

**A31 Shops can stock items that are still proposed.** As a game master's agent, I want to propose a shop, or stock for a shop, that includes new items in the same bundle, so an admin approves the items and the shop's stock in one step. *(agent_access, shops, items)*
- Added at the owner's request on 2026-12-03. Today a stock line can only name an item that already exists (`item_id`), and `propose_shop_stock` needs a shop that already exists.
- A bundle (A20) can hold new items, a new shop (A10), and stock lines for that shop or for an existing shop (A9, `propose_shop_stock`).
- A stock line can name an item by catalogue id or by a bundle temp id. A stock line can name its shop by shop id or by a bundle temp id.
- The existing stock rules still apply to each line: the item is not retired, a stacked item takes bundle units and any other item takes 1, percents run from 0 to 1000, and a shop does not get the same item and bundle units twice.
- Approval creates the items, then the shop, then its stock, all together. Rejection creates nothing. An admin can still approve one item alone. The shop's stock then waits for its items.
- Undo works as in A20 and A13: it is refused with a reason if the shop or an item was changed or used since.
- This changes A10 and A20.

Settled: roll outcomes (A19) are dropped, the loot table (A21) is the existing container slots, and downtime actions cost only downtime points with no limits besides their dates (A22). Nothing is open.

