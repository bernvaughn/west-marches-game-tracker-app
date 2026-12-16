## Round 35: more from the MCP, from club feedback (2026-12-05)

A game master at Vassalboro Public Library used the MCP to draft a whole seasonal set (items, a downtime action, a shop) and sent four reports about gaps. These stories answer them. Quest proposals (A32) come from the first report, the shop choices (A33) from the second, the site admin route (A34) from the third, and the coin unit (A35) from the fourth. Everything agents propose still needs a club admin to approve it, except A34, which sends a report and changes nothing on the site.

**A32 Agents propose quests.** As a game master's agent, I want to propose a quest, a change to a quest, or the retirement of a quest, so a whole themed set can be drafted without entering the quest by hand. *(agent_access, quests, items)*
- Add `propose_quest`, `propose_quest_update` and `propose_quest_retire`. They work like the downtime action ones (A16, A17). A club admin approves them (A18). Nothing exists or changes until then.
- A quest has a name, a description, a start and end date (Q2), a completion limit for the club and one per character (Q3), a list of required items with quantities, and a list of rewards (coins, items with quantities, or both) (Q1). Coins cannot be required, since quests take items only.
- A required item or a reward item names a catalogue item by `item_id`, or an item in the same bundle by `item_ref` (A20).
- Update and retire name the quest the way downtime actions are named. They refuse with a clear reason if the quest changed since the proposal (the same stale check as A17 and A18). Quests are never deleted. Retiring sets an end date.
- A bundle (A20, A31) can hold one quest alongside its items, shops, stock and downtime action. Approval creates everything together and rejection creates nothing. The quest waits for its items.
- `validate` (A24) checks the new kinds. It returns the admin's diff, every problem at once, and the pending-proposal cap.
- The same limits apply as for other proposals: an idempotency key, and at most 20 pending proposals per connection.
- Undo works as in A13 and A18. It is refused with a reason if the quest was changed or turned in since.
- This changes A20.

**A33 Agents can see the shop look choices.** As a game master's agent, I want to know which colours, silhouettes and buildings a shop can have, so I choose a themed look instead of guessing or getting a plain default. *(agent_access, shops)*
- `describe_mcp` (A30) lists the allowed values for `color`, `silhouette` and `building` under its allowed values, each with its short label (for example `ember`, "Ember").
- When `validate` or a propose tool refuses one of these values, the message lists the valid choices.
- The tool descriptions for `propose_shop` and shops in a bundle say what a blank value does. A blank colour, silhouette or building quietly becomes the default: parchment, hooded trader and general store. Choosing is encouraged.
- This changes A10 and A30. It does not make the fields required.
- Open question: whether to also show which `street_position` values are free. See Open questions.

**A34 Agents report to the site admins.** As a game master's agent, I want to send a bug report or feature idea about the app itself to the people who run it, so it does not sit in the club's own queue where nobody can act on it. *(agent_access, accounts)*
- Add a tool, `report_to_site_admins`, with a kind (bug or feature), the text, and an optional related tool name. It uses the same record and triage as the footer form (U114): a site feedback record that is open, handled or closed on the site-admin list at /site/feedback/. No new list and no new model.
- The record names the person who connected the agent and the connected club. It is marked as sent through an agent, so the site admin can tell it from a form report. Nothing on the site changes.
- It follows the form's rules: the text is required and has the same length limit, and sending is rate limited per person, with the same limit as the form. Repeating the same open text from the same person returns the existing report.
- It is not propose-and-confirm. A report is only a message, so it goes straight to the site admins.
- The form's wording applies: app problems and feature ideas only, not requests for loot, corrections or rulings from a club admin.
- Make the club route clear too (A26). `propose_feature_request` says plainly in its description that it goes to this club's admins, and that app bugs and ideas go to the site admins with `report_to_site_admins`. `describe_mcp` and `search_site_features` say the same.
- This changes A26.

**A35 Agents know the coin unit.** As a game master's agent, I want every coin amount in the MCP to state its unit and how coins convert, so I do not store 50 copper when I meant 50 silver. *(agent_access, downtime, ledger)*
- Coin amounts are in copper. The field names stay as they are: `coins` on downtime reward entries, `coins_cp` on awards, and `value_cp` on items. Nothing is renamed.
- The conversion is 10 copper = 1 silver, 10 silver = 1 gold, 10 gold = 1 platinum, as in U8. So 5 sp is 50, 1 gp is 100, and 1 pp is 1,000. The tool descriptions give this with a short example.
- The tool descriptions for `propose_downtime_action`, `propose_downtime_action_update`, `propose_awards` and `propose_item` state that the number is copper, and `describe_mcp` (A30) lists the coin units and the conversion.
- Reward entries in `get_downtime_action`, and in proposals and bundles that carry downtime rewards, show the formatted amount beside the number (for example 50 and "5 sp"), as `search_items` does, so a proposer can check what was stored.
- This changes A15 and A30.

Open questions:
- **Street positions (A33).** Should agents also see which `street_position` values are valid and taken, so they can pick a free spot? It was an optional extra in the report.

