## Round 46: Town view (2026-12-11)

This round adds user stories for the Town view. The Shops page becomes Town and replaces many top bar links. It is docs only: it changes no code, no templates, and no migrations.

### Rules every story shares
1. **Top bar order.** The top bar shows Dashboard, Character, Town, Sessions, Stats, in that order. Visual order equals collapse priority. Quests, Downtime, Map, and The Fallen leave the top bar but stay in the side menu. Labels drop first, then links drop, as today (U58).
2. **One building per action and per open quest.** One building per live downtime action and one per open quest. "Open" means live and not full (same as the quest board). Ended quests disappear. Upcoming and ended downtime actions show no building. The downtime screen and quest board stay and are linked from Town.
3. **One street, one order.** Shops, quests, downtime actions, cartographer, and graveyard are all ordered in the Street editor in one combined order. New ones are added at the end. Blank lots keep working (U60, U65, PR 911).
4. **Building types.** New building types include roads out of town, caravans leaving, animal tenders, building sites, and similar decorative art. The same list is available for every kind of place. Admins pick them.
5. **One scale.** People are never as tall as buildings in other art. Measurable rule: figure height at most half of the shortest existing building. Same canvas ratio and monochrome-mask style as `shops/static/shops/buildings`.
6. **Kind signs and filter.** Each kind has a labelled, coloured sign with an icon (Shop, Quest, Downtime, Cartographer, Graveyard, Player stall), never colour alone. Contrast in both themes. Screen-reader name follows "Quest: <name>". Players can filter by kind with chips in the URL.
7. **Stalls and toggles.** Player stalls stay at the end of the street and follow shops. A disabled feature shows no buildings and no chip. Town shows while at least one building kind is on (extends U231).

### Stories

**U237 Shops page becomes Town.** As a player, I want the Shops page to become the Town page, so the old Shops URL and links land on Town and shop pages' "Leave" button goes to Town. *(shops)*
- Page title, heading, and URL name stay working.
- Old Shops links and shortcuts land on Town.
- Shop pages' "Leave" goes to Town.
- Acceptance: `GET /shops/` returns 200 and shows the Town street; a shop page's "Leave" link goes to `/shops/`.

**U238 Top bar has five links.** As a player, I want the top bar to show Dashboard, Character, Town, Sessions, Stats in that order, so the most-used pages are always reachable. *(site-wide)*
- Visual order equals collapse priority.
- Labels drop first, then links drop, as today (U58).
- `shortcut_order` on The Fallen, Quests, Downtime, Map is a build detail.
- Acceptance: top bar renders exactly those five links in that order at desktop width; collapse order matches.

**U239 Side menu keeps the rest.** As a player, I want Quests, Downtime, Map, and The Fallen to stay in the side menu, so I can still reach them. *(site-wide)*
- Town entry replaces Shops in the side menu.
- Keyboard shortcuts and command palette still reach them.
- Acceptance: side menu contains Quests, Downtime, Map, The Fallen, and Town; no Shops entry; shortcuts and palette work.

**U240 A building per downtime action.** As a player, I want one building on the street for each live downtime action, so I can click through to it. *(shops, downtime)*
- One building per live action (status = live).
- Upcoming and ended actions show no building.
- Clicking the building opens the downtime action page.
- Building shows the action's name.
- Acceptance: a club with two live actions shows two downtime buildings; an upcoming action shows none; clicking opens the action page.

**U241 A building per open quest.** As a player, I want one building on the street for each open quest, so I can click through to it. *(shops, quests)*
- "Open" = live and not full (same as the board).
- Ended quests vanish.
- Upcoming and full quests show no building.
- Clicking the building opens the quest page.
- Building shows the quest's name.
- Acceptance: a club with three open quests shows three quest buildings; a full quest shows none; an ended quest shows none.

**U242 Click through the town.** As a player, I want every building to be a link with a hover/focus lift and tooltip, so I can explore the town. *(shops, quests, downtime)*
- Every building is a link with a hover/focus lift and tooltip.
- Downtime screen and quest board link to Town and back.
- "Find in town" on a quest or action highlights its building.
- Acceptance: keyboard tab order follows street order; hover/focus lifts the building; tooltip shows the name; "Find in town" scrolls to and highlights the building.

**U243 One street, one order.** As a club admin, I want the Street editor to list every kind in one order, so I can drag to reorder shops, quests, downtime actions, cartographer, and graveyard together. *(shops)*
- Single drag-and-drop list across all kinds.
- Saved order is the single source of truth.
- New ones are added at the end.
- Blank lots keep working (U60, U65, PR 911).
- Acceptance: the editor shows all kinds interleaved; drag reorders across kinds; save persists the combined order; blank lots render as before.

**U244 Each place has a chosen building.** As a club admin, I want a building field on shops (exists), quests, downtime actions, cartographer, and graveyard, so each place shows its chosen building. *(shops, quests, downtime, map)*
- Building field on quests, downtime actions, cartographer, graveyard.
- Default for old rows.
- Form shows preview like U47.
- Acceptance: each form has a building picker with preview; existing rows get a sensible default; saving persists the choice.

**U245 New building types.** As a club admin, I want new building types (road out of town, caravan leaving, animal tenders, building site, and similar), so I can pick them for quests, downtime actions, and other places. *(shops, quests, downtime)*
- Same list for every kind of place.
- Admins pick them.
- Art is original and generic.
- Acceptance: the building picker includes the new types; they render at the same scale; they are available for all kinds.

**U246 One scale.** As a player, I want people in the art to never be as tall as buildings, so the street looks consistent. *(shops, quests, downtime)*
- Measurable rule: figure height at most half of the shortest existing building.
- Checked by a test over the art files.
- Same canvas ratio and monochrome-mask style as `shops/static/shops/buildings`.
- Acceptance: a test passes measuring figure height versus building height; all art uses the same canvas ratio.

**U247 Fixed cartographer building.** As a player, I want a fixed cartographer building while the map is on, so I can open the maps index from town. *(shops, map)*
- One per club while the map feature is on.
- Opens the maps index.
- Cannot be deleted or duplicated.
- Acceptance: cartographer building appears when map is on; clicking opens the maps index; it cannot be deleted or duplicated in the editor.

**U248 Fixed graveyard building.** As a player, I want a fixed graveyard building while The Fallen is on, so I can open The Fallen page from town. *(shops, player_characters)*
- One per club while The Fallen (graveyard) feature is on.
- Opens The Fallen page.
- Cannot be deleted or duplicated.
- Acceptance: graveyard building appears when The Fallen is on; clicking opens The Fallen page; it cannot be deleted or duplicated in the editor.

**U249 Move the fixed buildings.** As a club admin, I want to set the cartographer and graveyard positions in the Street editor like any other building, so I can place them where I want. *(shops)*
- Positions set in the Street editor like any other.
- Building type editable.
- Defaults after the shops, before player stalls.
- Acceptance: the editor allows moving cartographer and graveyard; building type can be changed; on release they default after shops, before stalls.

**U250 Kind signs.** As a player, I want each kind to have a labelled, coloured sign with an icon, so I can tell a quest building from a shop building. *(shops, quests, downtime, map, player_characters)*
- Signs for Shop, Quest, Downtime, Cartographer, Graveyard, Player stall.
- Never colour alone.
- Contrast in both themes.
- Screen-reader name "Quest: <name>".
- Acceptance: each building shows its kind sign with label, colour, and icon; screen reader reads "Quest: Wolf hunt"; both themes pass contrast.

**U251 Filter by kind.** As a player, I want chips for each kind to filter the street, so I can see only quests or only shops. *(shops, quests, downtime)*
- Chips for each kind, multi-select, in the URL.
- Works with existing tabs (All, Player Shops, Favorites).
- Empty state when no buildings match.
- No sideways scroll on phones.
- Acceptance: selecting Quest chip shows only quest buildings; URL reflects filter; combining with tabs works; phone wraps with no scroll.

**U252 Stalls and toggles.** As a player, I want player stalls to stay at the end of the street and follow shops, and a disabled feature to show no buildings. *(shops, quests, downtime, map, player_characters)*
- Player stalls stay at the end and follow shops.
- Disabled feature shows no buildings and no chip.
- Town shows while at least one building kind is on (extends U231).
- Acceptance: stalls render after all club buildings; shops off hides shop buildings and shop chip; Town stays visible while any kind is on.

**U253 Existing clubs on release.** As a club admin, I want existing clubs' shop positions and filler unchanged on release, and new buildings appended after the shops, so no player sees a shop move. *(shops)*
- Shop positions and filler unchanged.
- New buildings appended after the shops.
- No player sees a shop move.
- Acceptance: an existing club's street looks identical for the shop section; new kinds appear after the last shop.

**U254 Phone and keyboard.** As a player, I want the street to wrap on phones with no sideways scroll, tab order to follow street order, art to be decorative, and signs to be text. *(shops, quests, downtime, map, player_characters)*
- Rows wrap, no sideways scroll.
- Tab order follows street order.
- Art is decorative; signs are text.
- Acceptance: phone width wraps rows; tab order matches visual order; signs remain readable when images are off.

**A62 Agents set buildings.** As a game master's agent, I want `propose_quest` and `propose_downtime_action` to carry a `building` field, and `describe_mcp` to list all building types, so agents can propose buildings for quests and downtime actions. *(agent_access, quests, downtime)*
- `propose_quest` and `propose_downtime_action` carry `building`.
- `describe_mcp` lists all building types (extends A33).
- Blank means the kind's default.
- Shops gain the new types.
- Acceptance: MCP propose calls accept `building`; `describe_mcp` returns the full building type list; omitting `building` uses the kind's default.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Shop `street_position`, min/max gap, stall gap (U60, U65) and blank-lot PR #911 | One order for shops only; filler lots from gaps | One order across kinds; owner decision on whether gaps stay per club or become real entries in the one order |
| Quest board "taken down" and Full quests (`quests/views/play.py`) | Board shows ended/faded; ended vanish | Town shows only open quests; board stays |
| Downtime play page filters now / upcoming | Page filters live vs upcoming | Town shows live actions only; page stays |
| Shop colour (U47) | Colours the building | Keeps colouring; kind sign has its own colour |
| Round 45 toggles (U228, U231) | Town follows toggles | U231 already says Town stories apply per feature |
| A33 shop look choices on MCP | Shops have building choices | Extended by A62 |
| Existing 10 buildings and 10 silhouettes | Shops use them | Kept; silhouettes are shop keepers only |
| Keyboard shortcuts and menu search | Reach all pages | Still reach the moved links |
| Side-menu icon groups (U167 later change) | Groups exist | Town heading gains Town; check `MENU_GROUPS` |

### What this changes
- `docs/USER_STORIES.md`: adds Round 46, stories U237 to U254 and A62.
- `docs/DATA_MODEL.md`: adds a Town note to the shops/Club section.

### Out of scope
1. Code, templates, and migrations; this round is docs only.
2. The build stories that add building fields, extend the Street editor, and render the new art.
3. Exact kind sign colours and icons (owner picks at build time).
4. Whether roads and caravans may be decorative with no link (open question 4).
5. Screenshots; decided in review.

### Open questions
1. Do upcoming quests and actions show a building, greyed, for GMs and admins? Proposal: no.
2. Does a full quest (max completions reached) keep a building? Proposal: no, same as the board's "Full" notice.
3. Exact scale number for people versus buildings. Proposal: at most half of the shortest existing building.
4. Can every building type be used for every kind (a caravan as a shop)? Proposal: yes. Roads and caravans may be decorative with no link? Needs owner view.
5. Does the cartographer link to the map index or to one chosen map when a club has several? Proposal: the index.
6. When all five features are off except none, is Town hidden? Proposal: Town hides when no kind has buildings.
7. Kind sign colours and icons: proposed Bootstrap icons shop, journal-text, hourglass-split, map, flower1; the owner picks colours.
8. Do gaps (blank lots) stay a club setting, or become real "blank" entries in the one order? (PR #911 overlap.)
9. Does the Town show decorative art (roads, caravans) that is not a place at all? Proposal: no, only chosen buildings.
10. Does a player stall need a kind filter chip apart from the "Player Shops" tab? Proposal: yes, both reach the same result.

### Decisions made without the owner
1. Round 46 and U237+/A62+ numbering.
2. "Open quest" = live and not full; upcoming and ended actions show no building.
3. Fixed buildings sit after shops and before stalls on release.
4. Town stays visible while any building kind is on.
5. Old Shops URL and links go to Town.
6. Kind sign colours decided at build time.
7. Art scale rule is a testable ratio (figure height at most half of shortest building).
8. Every proposal above that the owner did not give.

