## Round 48: mini adventures in downtime actions (2026-12-11)

This round adds user stories for mini adventures in downtime actions. It is docs only: it changes no code, no templates, and no migrations. It builds on the downtime action (D2), the weighted pick and wheel (D3), the ledger note (D9), the action detail table (D10), the replay (D11), character stats (U116), death and archive (U138-U147), item tags (U204, U205), the Town view (U240), the agenda (U70), feature toggles (Round 45), and the MCP downtime tools (A16-A19, A23, A24).

The owner wants to overhaul downtime actions so that instead of one loot table, a player goes through a few choose-your-own-adventure prompts with prerequisites that lead to outcome loot tables. Show only chosen "potential awards", for example "wolf pelts, wolf teeth + 2 other potential items", with secret awards behind some paths.

### Rules every story shares
1. **Optional adventure.** An adventure is optional on a downtime action. A plain action with one table keeps working, and so does every existing action.
2. **A tree of prompts.** A prompt has choices. A choice leads to another prompt or to an outcome table. Each prompt is reached from one choice (no loops, no merging). At most 4 prompts on any path, at most 6 choices per prompt.
3. **Gates.** A choice has at most one gate: an item the character holds, an item tag (the character holds an item with that tag), or an ability score at or above a fixed value (1 to 30). No dice, no skills, no item boosts. These may come later (out of scope).
4. **Item and tag gates show locked.** Item and tag gates show as locked with the requirement ("Needs: Wolf bait", "Needs an item tagged Light"). An ability-gated path is hidden when not met, and its awards are not counted.
5. **Gate checks the sheet as it is now.** Nothing logs stat or item changes. No other anti-abuse measures.
6. **Points spent at start, choices cannot be undone.** Points are spent when the adventure starts. Choices cannot be undone. Progress is saved, so leaving and coming back resumes at the same prompt.
7. **Awards shown and secret.** The action lists the awards the GM chose to show, plus "+ N other potential items". Other awards stay secret until they are won.
8. **The end is the same as today.** A weighted pick in the outcome table, the wheel (D3), the reward, and the ledger.

### Stories

**D12 An adventure is optional.** As a club admin, I want an action to work with or without an adventure, so plain actions with one table keep working exactly as before. *(downtime)*
- The action form has an "Add an adventure" section. Without it, the action behaves exactly as D2: one table, one spend, wheel.
- Existing actions are unchanged.
- Acceptance: a plain action spends points and picks one entry as before; an action with an adventure starts the adventure instead of the single-table pick.

**D13 Build an adventure.** As a club admin, I want to build an adventure tree of prompts, choices, gates, and outcome tables, so the action becomes a choose-your-own-adventure. *(downtime)*
- The club admin form lets the admin add prompts (text), choices (label, optional hint, optional gate, goes to: new prompt or outcome). Limits from rule 2: at most 4 prompts on any path, at most 6 choices per prompt.
- Every prompt needs at least one ungated choice, so nobody is stuck. Every path must end in an outcome with at least one entry.
- Saving validates the whole tree and lists all problems at once (like A24). Only club admins can edit.
- Acceptance: a loop, an empty outcome, an all-gated prompt, a 5th prompt, and a 7th choice are each refused; a valid tree saves and reopens as saved.

**D14 Outcome tables.** As a club admin, I want each outcome to be a weighted table like D2, plus a "Show to players" tick per entry, so I control what players see. *(downtime)*
- Each outcome has a table: label, weight, coins, items, order (as D2), plus a "Show to players" boolean per entry, default on.
- Chances are shown to the admin as percentages.
- Acceptance: two outcomes with different tables; an entry with the tick off is flagged secret.

**D15 Walk through an adventure.** As a player, I want to start an adventure on the Downtime page, see one prompt at a time, make choices, and reach a wheel and reward, so the adventure plays like a mini game. *(downtime, player_characters)*
- On the Downtime page (U25 character) the player taps "Start the adventure": a confirm modal shows the cost; points are spent; the first prompt shows with its choices; each pick shows the next prompt; the last pick shows the wheel for that outcome, then the reward.
- One prompt at a time. Works without JavaScript (plain pages).
- Acceptance: a 3-prompt path ends in a result; the balance dropped once, at the start.

**D16 Gated choices.** As a player, I want choices with gates to show as locked or hidden based on what my character has or can do, so I know why I cannot pick them. *(downtime, player_characters)*
- Item gate: the character holds at least 1 of the item; stacks count; the item is not used up.
- Tag gate: the character holds at least 1 item with the tag.
- Ability gate: the ability score (Strength...Charisma) is at or above the fixed value; a blank score counts as not met (U116).
- Item and tag gates show as locked with the requirement and cannot be picked. Ability-gated choices are hidden when not met.
- The server re-checks at the moment of the pick, so a stale page cannot pick a locked choice.
- Acceptance: each gate type, met and unmet; a locked choice picked by a crafted request is refused; a hidden choice is absent from the page.

**D17 Choices cannot be undone.** As a player, I want my choices to be final, so the adventure has weight and I cannot retry a path. *(downtime)*
- No back button, no restart, no refund. Reload or leave: the Downtime page shows "Continue <action>" for that character and resumes at the same prompt.
- One unfinished run per character and action. A character who is dead or archived cannot continue (U138-U147) until fixed; points stay spent. A run may finish after the action's end date.
- Acceptance: reload at prompt 2 shows prompt 2 with the earlier pick listed; no way to change it; starting again is a new spend.

**D18 Potential awards on the action.** As a player, I want the action card and detail to show the awards the GM chose to show, plus "+ N other potential items", so I know what I might get without seeing secret awards. *(downtime)*
- The action card and detail list the shown awards by name, then "+ N other potential items" where N is the number of secret entries counted across the paths the character can see.
- Replaces the D10 table for adventure actions (no chances shown). Plain actions keep the D10 table.
- Acceptance: "Wolf pelts, wolf teeth + 2 other potential items"; with N = 0 no "+" text.

**D19 Potential awards on each choice.** As a player, I want each choice to show the awards reachable through it, so I can weigh my options. *(downtime)*
- Under each choice a "Loot hints" row of item icons, no names: up to 4 icons in a shuffled order, then "+N more". A screen reader hears "Loot hints: N possible rewards".
- The shuffle is seeded by the run, so it stays the same on reload. Dedupe by name.
- A locked choice shows its hints too. A hidden (ability) choice shows nothing.
- A secret award counts toward the total but shows no icon.
- Acceptance: two sibling choices show different icons; a locked choice shows lock and hints; more than 4 rewards show "+N more".

**D20 Secret awards.** As a club admin, I want secret awards to stay secret until won, so players cannot read them in the page source. *(downtime)*
- A secret entry's name, items, and coins are not sent to the page (not just hidden by CSS) until won.
- On the wheel its slice reads "?" and is neutral; the result reveals it.
- Agent read tools (A64) hide it from non-admin readers (agents propose for admins, so they see all; players' pages and player-facing JSON must not).
- Acceptance: page source of a player view has no secret name.

**D21 The result remembers the path.** As a player, I want the result and history to show the choices I made, so the adventure tells a story. *(downtime, ledger)*
- DowntimeResult stores the choices made. Result modal and character history show the path in plain words.
- Ledger note: "Downtime: Hunt the wolves - Follow the tracks, Wait at the ford - Wolf pelts". No link (D9). Club ledger filter for downtime still works. Replay (D11) replays the same result.
- Acceptance: the result modal lists the prompts and choices in order; the ledger note includes the path.

**D22 Existing actions and toggles on release.** As a club admin, I want every existing action to spend as before, so the release changes nothing for clubs that do not use adventures. *(downtime)*
- No change to existing data. Downtime off (Round 45) hides adventures; in-progress runs are kept and restored.
- Town (U240) building, agenda (U70), and "has no rewards" rules unchanged.
- Acceptance: after release every action spends as before.

**A64 Agents read and propose adventures.** As a game master's agent, I want to read and propose downtime actions with nested adventures, so a GM can set up adventures through their agent. *(agent_access, downtime)*
- `propose_downtime_action` and update accept an optional nested `adventure` (prompts, choices, gates by item id or tag name or ability name and value, outcomes with entries and a `shown` flag). `get_downtime_action` returns it.
- Same limits as D13; `validate` (A24) reports all problems; admin review shows before/after and the preview (A23); nothing applies until approval; items in a bundle by temp id (A20).
- `describe_mcp` documents it.
- Acceptance: a valid 2-prompt proposal reviews and approves; a loop is refused with every problem named.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Optional adventure | `DowntimeAction` + `DowntimeEntry` only; `downtime.services.spend()` picks one entry at once | spend() stays for plain actions; adventures start a run |
| Points spent at start | `spend()` already writes the spend entry before the pick | Same entry kind, new source text |
| Wheel (D3) draws every entry label | Every entry gets a slice | Secret entries need "?" labels (D20) |
| D10 table shows chances | Table with weight percentages | Not for adventure actions |
| D9 ledger note, no link | Note with action and entry | Longer note with the path |
| Gates | `Item.tags` + `ItemTag` (U204/U205, tag retire rule open, Round 44); `Character.strength...charisma` null or 1-30 | "Holds are not a separate record" so owned = held (DATA_MODEL); inventory lock does not matter because gates consume nothing |
| U25 one character everywhere | The run belongs to the top-bar character | Run uses the selected character |
| Dead/archived (U138-U147) | `life.require_can_act` on spend | Also on every pick |
| Agenda (U70), Town (U240), toggles (Round 45) | Unchanged | Unchanged |
| MCP A16-A19, A23, A24 | Extended by A64 | Adventure fields added |
| Anti-abuse | A player can change a score or buy an item to pass a gate | Accepted by the owner |

### What this changes
- `docs/USER_STORIES.md`: adds Round 48, stories D12 to D22 and A64.
- `docs/DATA_MODEL.md`: adds a note for adventure prompt, choice, gate, outcome table, and adventure run under downtime.

### Out of scope
1. Code, templates, migrations; the build story.
2. Skills, rolls, and item boosts.
3. Consuming a gate item.
4. Shared outcome tables.
5. Loops and merged paths.
6. Several gates on one choice.
7. Anti-abuse measures.
8. Art.

### Open questions
1. **Does "other potential items" count entries or distinct items?** Proposal: entries.
2. **May one outcome table be shared by several paths?** Proposal: no, each path owns its table.
3. **May a choice carry two gates (item AND score)?** Proposal: one for now.
4. **Edit or delete a prompt or choice while runs are in progress or used.** Proposal: text always editable; delete refused while a run stands on it or a past result used it.
5. **Should gate items be used up as an option later?** Proposal: later, not now.
6. **Retired tag or retired item as a gate.** Proposal: still counts; the form marks it retired (follows Round 44 open question).
7. **Should secret slices show "?" on the wheel, or should the wheel show only shown entries' slices?** Proposal: "?".
8. **Do locked choices show their awards?** Proposal: yes.
9. **A character that cannot continue (dead/archived): refund points?** Proposal: no.
10. **Plain actions may also hide entries?** Proposal: yes with the same flag; then D10 shows shown rows, "+ N other", and no chances.

### Decisions made without the owner
1. Round 48, D12 to D22 and A64 numbering (main ends at U267, D11, A63).
2. Tree shape with no loops or merges; limits 4 prompts and 6 choices per prompt.
3. One gate per choice: item, tag, or ability.
4. At least one ungated choice per prompt; every path ends in an outcome with at least one entry.
5. Gate item is not used up; blank ability counts as unmet.
6. Secret awards are not sent to the page; wheel shows "?" slices.
7. Progress saved and resumed; no refund; run finishes after end date.
8. N counts entries; plain actions keep D10 chances.
9. Saving validates the whole tree and lists all problems.
10. Locked choices show their awards; hidden choices show nothing.
11. Agents get A64 with the usual admin approval and bundle temp ids.

