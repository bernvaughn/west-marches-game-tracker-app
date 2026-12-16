## Agent access (MCP): proposed stories

MCP (Model Context Protocol) is a standard way for an AI agent to call a list of named actions on another program. The app would publish a small set of actions, and a game master's agent connects to them and uses them on the GM's behalf. These stories are drafts for you to cut or change.

Design principles:

- The agent acts as the game master who connected it, with that GM's permissions in one club and nothing more.
- The agent **proposes**; the game master **confirms** on the site. Nothing changes a balance or an inventory until the GM confirms. Agents misread notes, and the ledger is append-only, so a mistake is cheaper to catch before it lands.
- **Everything is propose-then-confirm** in the first version; no change applies directly.
- Applied changes go through the same rules and ledger as anything a GM does by hand, and are marked as recorded through an agent.
- Shop proposals are approved by club admins, not game masters (differs from items, A5).

**A1 Connect my agent.** As a game master, I want to connect my agent by signing in to the app with my own account, choosing one club, and approving the connection, so I do not have to copy secrets around. I can see my connected agents, when each was last used, and revoke any of them. For agent software that can only use a fixed token, I can create a personal token for one club instead, which I can also revoke. *(agent_access, accounts)*

**A2 Look things up.** As a game master's agent, I want to list the club's characters and search its item catalogue, so I can match names in session and loot notes to real records. It cannot see player emails, messages, or other clubs. *(agent_access)*

**A3 Propose awards from notes.** As a game master, I want my agent to turn my session and loot notes into a proposed batch of awards (coins or items for named characters, each with a note and a date), so I do not type them in by hand. Nothing is applied yet. Sending the same batch twice does not create two. *(agent_access, ledger)*

**A4 Review and confirm.** As a game master, I want to see the proposed batch on the site, fix or remove lines, and confirm it, so that the awards are applied to the ledger with my name and the note "recorded through an agent". *(agent_access, ledger, player_characters)*

**A5 Propose new items.** As a game master, I want my agent to propose a new catalogue item (name, description, traits, value) when loot is not in the catalogue, instead of guessing a match, and I or a club admin approve it before it can be awarded or stocked. *(agent_access, items)*

**A6 Undo a batch.** As a game master, I want to reverse a confirmed batch in one step, which adds reversing ledger entries and leaves the history intact. *(agent_access, ledger)*

**A7 Map updates from notes (coming soon).** As a game master, I want my agent to propose visits, discovered or explored credit, and encounters from my session notes, reviewed and confirmed the same way (M7, M12, M14). This is planned for soon after the first version, not part of it. *(agent_access, map)*

**A9 Agent reads the club's shops.** As a game master's agent, I want to list the club's shops. I want to read one shop's details, so I can see what each shop sells. It is read only and club scoped. The results show each shop's stock rows: item name, quantity, bundle units, and percent overrides. *(agent_access, shops)*

**A10 Agent proposes a new shop.** As a game master's agent, I want to propose a new shop with `propose_shop`. The club reviews it before the shop exists. The proposal follows the shop form rules. Name is required and unique in the club, case-insensitive. Text limits apply. Sell and buy percents run from 0 to 1000. No shop exists until a club admin approves. An optional idempotency key returns the same proposal when repeated. A pending proposal with the same name from the same connection returns the same proposal. At most 20 pending shop proposals per connection. *(agent_access, shops)*

**A11 Admin reviews with before and after.** As a club admin, I want to list proposed changes with a status filter. I want to open a detail page with a before and after table. I check the shop before I decide. The proposal result links to the detail page. Club admins only. A game master or player gets 403. *(agent_access, shops)*

**A12 Admin approves or rejects.** As a club admin, I want to approve or reject a pending shop proposal. So an approved shop is created and a rejected one is not. A decided proposal cannot be decided again; the app shows an info message. Every step is written to the token audit log: propose, approve, reject, undo. *(agent_access, shops)*

**A13 Admin undoes an untouched shop.** As a club admin, I want to undo an approved shop proposal. Undo deletes the shop only if it is untouched. The app refuses if the shop was edited. It refuses if the shop has stock, rotations, favourites, or ledger entries. It refuses if the shop is already gone. The refusal message says why. There is no Retire feature and no hidden flag. The app never deletes data that has history. *(agent_access, shops)*

**A14 Approvals dropdown entry.** As a club admin, I want the approvals dropdown to show "Proposed changes" with the pending count. So I can open the proposed changes list from any page. Club admins only. *(agent_access, shops)*

**A15 Agent reads the club's downtime actions.** As a game master's agent, I want to list the club's downtime actions with their current status (live, upcoming, ended), and read one action by id. It is read only and club scoped. *(agent_access, downtime)*

**A16 Agent proposes a new downtime action.** As a game master's agent, I want to propose a new downtime action (name, description, cost in points, start and end dates) with `propose_downtime_action`. The club reviews it before the action exists. The proposal follows the downtime action form rules. Name is required and unique among active actions in the club, case-insensitive. Text limits apply. Cost is 1 or more. The end date is not before the start date. No action exists until a club admin approves. An optional idempotency key returns the same proposal when repeated. A pending proposal with the same name from the same connection returns the same proposal. At most 20 pending proposals per connection. *(agent_access, downtime)*

**A17 Agent proposes editing or retiring a downtime action.** As a game master's agent, I want to propose changing named fields of an existing downtime action (`propose_downtime_action_update`) or retiring one by setting its end date (`propose_downtime_action_retire`). The action is identified by name, case-insensitive. Nothing changes until a club admin approves. Actions are never deleted; retiring sets an end date. *(agent_access, downtime)*

**A18 Admin reviews and decides downtime action proposals.** As a club admin, I want to open a downtime action proposal's detail page with a before and after table, for create, update, and retire. I want to approve or reject it, and undo an approved one. Approval applies in one transaction and refuses with a clear reason if the action changed since the proposal. Undo restores the snapshot and refuses with a clear reason if the action was edited or used since, or has entries. Every step is written to the token audit log: propose, approve, reject, undo. Club admins only; a game master or player gets 403. *(agent_access, downtime)*

**A59 Agent pages long MCP lists.** As a game master's agent, I want to page through long read lists with `offset` and `limit`, so I can reach rows past the first 100. Each read list returns `total`, `has_more`, `offset` and `limit`, and I page to the end by repeating with `offset += limit` until `has_more` is false. I can filter the item catalogue by rarity, magic type, value range and missing weight, and ask for a compact item row. *(agent_access)*

**A69 Agent reads character options.** As a club admin's agent, I want to read the species, classes and backgrounds of my club, with their order and whether each is active, so I can plan changes. *(agent_access, character_options)*

**A70 Agent proposes character option changes.** As a club admin's agent, I want to propose adding, renaming, reordering, deactivating or reactivating a species, class or background. A club admin approves or undoes the proposal on the review page. Renaming updates the text on characters. Undo is refused when the option changed since, or when a character or starting entry uses an option I added. Only a club admin's connection can propose these changes; a game master's connection is refused with a plain sentence. *(agent_access, character_options)*

**A71 Agent bundles new character options with their starting equipment.** As a club admin's agent, I want to propose a new class or background together with its starting equipment entry in one bundle, so a new option arrives complete. The entry names the new option, so the option need not exist first. One review approves all of it in order, and undo reverses all of it. A name that repeats an existing or sibling option is refused, with every problem listed. Only a club admin's connection can propose a bundle with character options. *(agent_access, character_options)*

Not included: players' agents, spending a player's coins, and anything outside the connecting GM's club.

