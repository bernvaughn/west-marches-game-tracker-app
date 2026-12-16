## Round 45: per-club feature toggles (2026-12-11)

This round adds user stories for per-club feature toggles. It is docs only: it changes no code, no templates, and no migrations. A club admin can switch nine features on or off for their club — shops, quests, downtime, map, sessions, stats, newsletter, pets, and graveyard (The Fallen). All are on by default, so existing clubs do not change. Characters, inventory, and the item catalogue are always on and have no switch. When a feature is off, its navigation, pages, URLs, dashboard cards, town buildings, sheet panels, emails, and MCP tools are hidden or refused; its data is kept and comes back when the feature is switched on again.

Rules every story shares
1. The nine toggles are shops, quests, downtime, map, sessions, stats, newsletter, pets, and graveyard (The Fallen). All start on for new and existing clubs.
2. Characters, inventory, and the item catalogue are always on. They have no toggle.
3. "Admin" means a club admin unless the story says site admin.
4. A disabled feature's data is kept. Switching it back on restores the same data.
5. A toggle takes effect at once for everyone in the club.

### The nine toggles

**U225 The list of features and defaults.** As a club admin, I want a fixed list of togglable features, all on by default, so my club behaves exactly as it does today until I change a switch. *(accounts)*
- The nine features are shops, quests, downtime, map, sessions, stats, newsletter, pets, and graveyard (The Fallen).
- Every club starts with all nine on. Existing clubs keep all nine on; nothing changes on release.
- Characters, inventory, and the item catalogue are not in the list; they are always on.
- The list and the defaults are the same for every club; only the on/off state is per club.

**U226 Club admins set the toggles.** As a club admin, I want a "Features" section on Club settings with one switch per feature, so I can choose what my players can do between sessions. *(accounts)*
- One switch per feature, each with a plain-words line on what it hides.
- The switch saves with a notice confirming the change.
- GMs and players cannot see or post the Features section.
- Site admins can edit the toggles like a club admin.

**U227 Warn before turning a feature off.** As a club admin, I want to see what open work a feature has before I switch it off, so I understand what will be hidden and nothing is lost by surprise. *(accounts)*
- Turning a feature off shows a confirm step first.
- The page counts open work for that feature: open quests, pending stock requests, pending map requests, future sessions, pending downtime requests, open shops.
- Nothing is deleted or cancelled by switching off.
- The admin must confirm before the switch is saved.

**U228 Navigation hides disabled features.** As a player, I want navigation to leave out features my club has turned off, so I never click into something that is not available. *(accounts)*
- The top bar, side menu, side-menu search results, keyboard shortcuts, and club home tiles hide disabled features.
- An empty menu group disappears.
- Links to a disabled feature are not rendered anywhere on the site.

**U229 Dashboard cards and to-dos.** As a player, I want dashboard cards, to-dos, quick actions, and admin approval counts to skip features my club has turned off, so my dashboard only shows what I can use. *(accounts)*
- Provider cards for a disabled feature are gone.
- Ready to-dos for a disabled feature are gone.
- Quick actions for a disabled feature are gone.
- Admin approval counts for a disabled feature are gone.

**U230 Disabled URLs are refused.** As a player, I want a disabled feature's pages, forms, fragments, downloads, feeds, and public pages to return a refusal page, so no part of the feature is reachable by URL. *(accounts)*
- Pages, forms, htmx fragments, downloads, calendar feeds, and public pages for a disabled feature return the refusal page.
- The refusal page says the club turned the feature off.
- Club admins get a link to the Features section on the refusal page.
- Refused URLs use a plain "turned off" page with HTTP 404. (Proposed, owner to confirm; see open question 1.)

**U231 Town and street buildings.** As a player, I want town and street buildings to follow the toggles, so a disabled feature shows no buildings for it. *(shops, map, player_characters)*
- A disabled feature shows no buildings for it on the town or street view.
- Player stalls follow shops; the cartographer follows the map; the graveyard follows The Fallen.
- Building position order is kept for the features that stay on.
- Cross-ref the Town round: the Town round's stories apply to each feature's buildings when that feature is on.

**U232 Character sheet and stats.** As a player, I want sheet panels and stats to follow the toggles, so a disabled feature shows nothing on my character sheet or the stats page. *(player_characters)*
- Panels for a disabled feature hide: downtime points, quest log, map credit, attendance, pets, shop or stall.
- The stats page and stat cards follow their own toggles.
- Characters and inventory stay; the item catalogue stays.

Open questions:
- **Header stat numbers.** Does "stats" off also hide the character-level stat numbers in the header? Options: yes; no. (Proposed, owner to confirm; see open question 10.)

**U233 Emails.** As a player, I want emails for a disabled feature to stop, so my club's inbox only carries mail for features that are on. *(mail)*
- Session reminders, changed and cancelled sessions, RSVP mail, and newsletter mail stop when their feature is off.
- Preference pages hide the option for an off feature.
- Mail already queued is dropped at send time and logged.
- Required mail (welcome, password reset) never stops, whatever the toggles.

**A60 MCP hides disabled tools.** As a game master's agent, I want `describe_mcp` to list only enabled tools and to refuse disabled ones, so I never propose what the club has turned off. *(agent_access)*
- `describe_mcp` lists only enabled tools and says which features are off.
- A call to a disabled tool is refused with a plain error naming the feature.
- Read tools of always-on areas (characters, inventory, catalogue) stay available.
- Proposals of a disabled feature are refused at propose time. (See A61.)

**A61 Proposals, awards and bundles.** As a game master's agent, I want proposals, award lines, and bundles to respect the toggles, so nothing of an off feature enters the club through MCP. *(agent_access)*
- Proposals of a disabled feature are refused at propose time.
- Award lines for a disabled feature (for example downtime points) are refused.
- Bundles apply no part of a refused kind; `validate` reports it.
- Pending proposals of an off feature stay and show as "feature off" until the feature is back on. (Proposed, owner to confirm; see open question 9.)

**U234 Data is kept and restored.** As a club admin, I want switching a feature off and back on to give back the same data, so nothing is lost while the feature is off. *(accounts)*
- Rotations, rosters, requests, and history are untouched while a feature is off.
- Switching the feature back on restores the same data and navigation.
- Scheduled jobs skip an off feature and resume when it is back on.
- Ledger history still shows entries for an off feature.

**U235 Features that lean on each other.** As a club admin, I want each link between features to have a decided behaviour, so turning one feature off does not silently break another. *(accounts, downtime, quests, shops, map, play_sessions)*
- Attendance awards downtime points (P9): with downtime off, attendance is recorded but points are not given until downtime is back on. (Proposed, owner to confirm; see open question 6.)
- Quest rewards in downtime points: with downtime off, the reward is recorded but not paid out until downtime is back on.
- Quest-needed warning (U137) with quests off: the warning vanishes. (Proposed, owner to confirm; see open question 5.)
- Sell junk (U45/U56) with shops off: no. (Proposed, owner to confirm; see open question 4.)
- Map credit and XP with map off: level and XP still show. (Proposed, owner to confirm; see open question 3.)
- Coin and item rewards follow their own toggles; coins and inventory are always on.

**U236 Release and catch-up.** As a site admin, I want the feature toggles to ship without changing what any club sees, and a note in the data model, so the rollout is safe and the flag storage is documented. *(accounts, docs)*
- No migration changes what a club sees; all toggles ship on.
- New features ship with their toggle on.
- Add a "Features" note to docs/DATA_MODEL.md: per-club feature flags, default on, data kept. The stored shape is the build story's choice.
- The switches apply to newsletter and pets when those features ship.

### How the rules meet existing behaviour

| Rule | Existing behaviour | Decision |
| --- | --- | --- |
| Always-on areas | Characters, inventory, item catalogue, starting equipment, magic item requests have no flag today. | Always on; no toggle. |
| Item catalogue pages | Catalogue pages mention shops and quests; those mentions are hidden when the feature is off. | Hidden with the feature. |
| Ledger and sheet history | History for an off feature stays visible today. | Entries stay visible; decided. |
| Admin inbox and approval counts | Counts cover all features today. | Counts drop to zero for an off feature (U229). |
| Stats cards | Cards come from downtime, quests, map, sessions. | Each card follows its feature toggle (U232). |
| Session attendance and downtime points (P9) | Attendance awards downtime points today. | Attendance records; points wait for downtime to come back on (open question 6). |
| Quest-needed warning (U137) | A quest-needed item warns on the picker today. | Warning vanishes with quests off (open question 5). |
| Inventory lock (U195) on quest turn-in | The lock blocks turn-ins today. | Lock is independent of the quests toggle. |
| Sell junk (U45/U56) | Players can sell junk to shops today. | No selling with shops off (open question 4). |
| Map XP and levels | Map credit gives XP and levels today. | XP and levels still show with map off (open question 3). |
| Player stalls and stock requests | Stalls and stock requests follow shops today. | Stalls follow shops; requests wait while shops are off (U231, U234). |
| Site admin access | Site admins administer every club today. | Site admins can edit toggles (U226). |
| MCP demo data and field_help | MCP lists all tools today. | `describe_mcp` lists only enabled tools (A60). |
| The Town round | Town stories are still open. | Town round stories apply per feature when the feature is on (U231). |
| Newsletter and pets | Both features are still open tasks. | Their toggles apply when they ship (U236). |

### What this changes

- `docs/USER_STORIES.md`: adds Round 45, stories U225 to U236 and A60 to A61.
- `docs/DATA_MODEL.md`: adds a per-club feature flags note to the Club section.

### Out of scope

1. Code, templates, and migrations; this round is docs only.
2. The build story that stores the flag and checks it on every surface.
3. Whether a site admin sees a disabled feature's pages (open question 2).
4. Giving the three always-on areas a toggle later (open question 8).
5. Auto-rejecting pending proposals of an off feature; they wait (decision 4).
6. Screenshots; decided in review.

### Open questions

1. What does a refused URL show: 404 or a "turned off" page (U230)? Proposal: a plain page with HTTP 404.
2. Does a site admin see a disabled feature's pages (U226)?
3. Do level and XP still show when the map is off (U235)? Proposal: yes.
4. Can a player still sell junk when shops are off (U235)? Proposal: no.
5. Do quest-needed warnings vanish when quests are off (U235)? Proposal: yes.
6. Do session attendance points still award downtime points when downtime is off (U235)? Proposal: attendance records; points are not given until downtime is back on.
7. Is the history of toggle changes shown in the club history (U226)?
8. Do the three always-on areas get a toggle later? Out of scope now.
9. Do pending proposals of an off feature auto-reject or wait (A61)? Proposal: wait.
10. Does "stats" off also hide the character-level stat numbers in the header (U232)?

### Decisions made without the owner

1. Refused URLs use a plain "turned off" page with HTTP 404. (Proposed, owner to confirm; see open question 1.)
2. Toggle changes take effect at once for everyone.
3. Turning off warns first and deletes nothing.
4. Pending proposals and requests wait; they are hidden, not rejected.
5. Queued emails for an off feature are dropped at send time.
6. A site admin can edit toggles like a club admin.
7. Newsletter and pets toggles apply when those features ship.
8. Ledger entries stay visible in the history for an off feature.

