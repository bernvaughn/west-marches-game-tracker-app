## Round 25: menu icons, categories, and role colours (2026-11-26)

The hamburger menu has grown with every epic: Character, Town, Map, Club, Account, plus Game master and Club admin lists. It is text only, and people who are both players and game masters cannot tell at a glance which links are for them to play and which are for running the club. This round adds icons, regroups links by use, and colours role-only links with a key.

### Icons and categories (U167)

**U167 Add icons and regroup the hamburger menu by use.** As anyone in a club, I want every link in the side menu to show an icon and every category heading to show an icon, and I want the links regrouped into clear categories by use, so I can find pages faster and tell at a glance which links are for playing and which are for running the club. *(accounts, player_characters, shops, quests, map, downtime, items, ledger, sessions, agent_access, starting_equipment)*
- Every `NavEntry` gets a sensible Bootstrap Icons id. Entries without an explicit icon receive one based on their category.
- The current `MENU_GROUPS` (Character, Town, Map, Club, Account) are replaced with new categories that group links by what they are for. The proposed categories and their Bootstrap Icons ids are:

| Category | Icon | Links (by audience) |
|---|---|---|
| **Character** `person` | **Player:** My character, Character directory, New character, Character slips, Archived characters, Ledger (my history) |
| **Town** `shop` | **Player:** Shops, Quests, Downtime |
| **Map** `map` | **Player:** All maps, XP table, Map requests |
| **Club** `people` | **Player:** People, Message the admins, Request stock, Sessions, The Fallen, Items |
| **Account** `gear` | **Player:** (footer: Your clubs, Change password, Donate) |
| **Game Master** `person-gear` | **Game Master:** All characters, Award Loot to Party, Map requests, New map, Downtime points, Agent access, Agent connections, Agent batches, Proposed items, Downtime point requests, New session |
| **Club Admin** `gear-fill` | **Club Admin:** Members, Whitelist, Inbox, Club settings, Manage shops, Rotations, Manage quests, Item catalogue, Starting Equipment Templates, Agenda, Downtime actions, Attendance report, Session settings |

- The new categories replace `MENU_GROUPS` in `accounts/navigation.py`. Each category has its icon stored alongside it.
- The "Game Master" and "Club Admin" categories appear only for people who hold those roles. A person with both roles sees both.
- Moving a link between categories must not change its URL, its permission check, or its order within the category beyond what the new categories need.
- The `gm` and `admin` registration groups in `GROUPS` are kept for backward compatibility; existing `navigation.register` calls continue to work.
- The club home page (U60) and side menu (U59) adopt the new categories automatically via the updated `menu_sections` filter.

Later change: the categories and links in this table were proposed here and then changed by the shared menu contract (PR 643). The groups now in `MENU_GROUPS` are Home, Characters, Items and shops, Quests, Map, Sessions, Downtime and money, Club, Mail, Agent access, Account, and Site admin. Treat the code as the source of truth for what is in each group.

### Colour by role and the key (U168)

**U168 Colour role links and show a legend.** As a game master or club admin, I want links that are only for my role to be coloured by role with a text mark, and I want a small legend at the bottom of the menu explaining the colours, so I can distinguish player, game master, and club admin links without relying on colour alone. *(accounts)*
- Three design tokens in `static/css/tokens.css`: `--nav-role-player` (default, no colour), `--nav-role-gm`, `--nav-role-admin`. Each token defines a left-border colour and a badge background colour. Contrast is checked in both light and dark themes.
- Every coloured link also shows a short text mark: "GM" for game master links, "Admin" for club admin links. Player links get no mark. The mark is visible and available to screen readers (e.g. `aria-label="Game master only"`).
- The `NavEntry` gains an `audience` field: one of "player", "gm", "admin". Default "player". It is derived from the entry's registration group: entries registered in the `gm` group (check allows game masters and/or club admins) get "gm"; entries registered in the `admin` group (check allows club admins only) get "admin"; everything else gets "player". Where a check allows both game masters and club admins, the audience is "gm" (owner's rule).
- A legend partial `templates/components/_nav_key.html` is included at the bottom of the side menu. It shows only the roles the person actually has: a plain player sees no key; a game master sees the GM colour and mark; a club admin sees both GM and Admin; a person with both roles sees both.
- The legend uses the same design tokens and marks, so it stays consistent with the links.
- Works on phone width and with the keyboard. Does not change the top bar's collapsing rules (U32).

