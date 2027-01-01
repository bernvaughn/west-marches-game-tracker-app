# Downtime Market

Downtime Market is a game tracker for West Marches style D&D clubs. Game masters give characters coins, items and XP. Players spend their loot between sessions.

What it does:

- **Clubs.** Each club has its own members, item catalogue, shops, characters and data. One club never sees another's.
- **Characters and the ledger.** Players keep several characters. Every gain or loss of coins or items is a ledger entry with a note and a date.
- **Shops and selling.** Game masters run shops with stock and buy and sell percentages. Players can also list their junk in their own stall.
- **Quests and downtime.** Players turn items in for quest rewards and spend downtime points on actions.
- **Starting equipment.** Clubs set up templates by class and background, with choice groups, packs and starting coins.
- **Maps and sessions.** Hex maps, session scheduling with RSVPs, and a "ready for the next session" checklist.
- **AI agent access.** A game master's AI agent can connect over MCP and propose awards, items and shops. A person reviews and approves every proposal on the site.

It is a Django site with server-rendered pages and small htmx fragments, stored in SQLite. See [docs/stories/](docs/stories/) for the stories and [docs/DATA_MODEL.md](docs/DATA_MODEL.md) for a plain-language outline of the records.

## Local development

You need Python 3.12 or newer and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
export DJANGO_DEBUG=1
export DJANGO_SECURE_SSL_REDIRECT=0
uv run python manage.py migrate
uv run python manage.py seed_demo
uv run python manage.py runserver
```

`DJANGO_SECURE_SSL_REDIRECT=0` turns off the redirect to https. The dev server cannot serve https, so without it every page answers 301.

`DJANGO_DEBUG=1` is required. Without it the app refuses to start, because it wants a real `DJANGO_SECRET_KEY` outside debug mode. The tests set it for you.

Open http://127.0.0.1:8000/ and sign in with a demo login. `seed_demo` prints one password for all of them at the end of its output (look for `Password for all:`). It is safe to run again.

| Email | Role |
| --- | --- |
| `admin@example.com` | Site admin |
| `gm@example.com` | Club admin and game master |
| `alice@example.com` | Player (Aria Windrunner) |
| `bob@example.com` | Player (Borin Stonefist) |
| `cara@example.com` | Player (no character yet) |

The data lives in `db.sqlite3` in the project folder. Delete it and run `migrate` and `seed_demo` again for a fresh start. Set `DATABASE_PATH` to keep it somewhere else.

Edited CSS and JS show up without a hard refresh, and local development needs no `collectstatic`.

### Where things are

Each folder at the top level is a Django app: `accounts`, `player_characters`, `items`, `shops`, `ledger`, `quests`, `downtime`, `map`, `play_sessions`, `starting_equipment`, `agent_access` and a few more. `config/` holds the settings and URLs. `scripts/` holds the browser check scripts. Start with each app's `models.py` and `urls.py`.

### Tests and checks

```bash
uv run pytest                  # the full suite, in parallel
uv run pytest path/to/test_file.py -k keyword
uv run ruff check
uv run ruff format --check
```

Browser tests and the console sweep need Chromium and are skipped by default:

```bash
mkdir -p pw-browsers
PLAYWRIGHT_BROWSERS_PATH=./pw-browsers uv run playwright install chromium
PLAYWRIGHT_BROWSERS_PATH=./pw-browsers uv run pytest -m browser
PLAYWRIGHT_BROWSERS_PATH=./pw-browsers uv run python scripts/console_sweep.py
```

### New clubs and demo data

The site admin's "new club" form seeds a club with an XP table, character options, an item catalogue with SRD armor numbers, SRD weapon stats, the SRD Common magic items and SRD marks, SRD features (with usual species height and weight, SRD marks on feature options and idea prompts on backgrounds), the 339 SRD spells, the SRD spell grants of species and subclass features, 5 attendance points per session, 1 point each for the describe bonuses, the two starting equipment templates (2024 active, 2014 inactive), a General Store with its departments, and the SRD item tags with tagged SRD items. It seeds no characters, shops of its own, sessions or messages. `seed_starter_content` (`accounts/starter_content.py`) can add example starter content, such as downtime actions, a quest and a map, after `seed_new_club`, by plan and with a review page. The code is in `accounts` and `starting_equipment/seeding.py`, and [docs/DATA_MODEL.md](docs/DATA_MODEL.md#what-a-new-club-is-seeded-with) lists what a new club gets.

The seven standard starting packs are containers with their PHB contents, so a character can open them. Coin bags are containers with a coin range (min, max, optional round-to step) instead of slots; opening one rolls an amount and adds a coin line to the ledger.

`seed_demo` fills a demo club with characters, shops, quests and sessions so every page has something to show. Clubs that already exist do not get seed data added later. [docs/EXISTING_CLUBS.md](docs/EXISTING_CLUBS.md) lists the catch-up commands that bring them up to date.

Additional demo data:
- **Coin bag**: Coin purse (5 gp to 50 gp, rounded to 5 gp) is a container with a coin range.
- **Item tags**: the ten SRD item tags, with Longsword and other SRD items tagged (for example weapon, martial, sword, metal).
- **Magic starting items**: Aria (level 5) has an open common slot and an uncommon slot with a pending request for "Cloak of the Wandering Star"; Wren (level 2) has an open common slot.
- **Armor and worked AC**: Chain Mail and Shield carry SRD armor numbers. Borin holds both, marks them as worn and has his AC worked out (18).
- **Described character**: Borin has a look, height, weight and personality, and both describe bonuses are paid. Aria has a look only, so her prompt to describe her character stays open. Borin also picks the Champion subclass.
- **Loot and map**: the "Wolf den spoils" parcel is found at the Wolf Den. The Ruins of Karth wrap-up lists two tiles visited and credits the Sunken Shrine as explored.
- **Sessions and points**: Bob is the named guest GM for "The Sunless Cellar". The GM cleared one past RSVP point for Borin.
- **Join sheet**: the demo club has a tagline.
- **Multiclass**: Wren is Rogue 1 / Fighter 1, with a level history row.
- **Shop details**: the Wandering Caravan buys from a short list (Healing potion, weapons) and enchants items (+1, of Warning). Old Marta has her own first and return greetings.
- **Play copy**: Tilda has one play copy with a note and a Blessed condition.
- **Guest table**: Bob guest-GMs an "East ford" table at The Goblin Caves with one pending table update for Aria.
- **Hit points from levels**: Wren's max HP comes from fixed class levels, not a hand number. She also saves downtime points for "Explore the old watchtower".
- **Unworn armor**: Pip holds Leather Armor without wearing it, so the wear notice shows.
- **Message reply**: Bob's handled message about holy water has a reply from the game master.
- **Auto-approve link**: the "Friends of the table" invite link approves people at once. Rowan's join request still waits.
- **RSVP points**: Alice's and Bob's characters earned downtime points for their RSVPs to "The Sunless Cellar".
- **Canceled session**: "The Frozen Ford" is canceled with a reason.
- **Weekly limit**: the downtime action "Stand a night watch" can be taken once a week.
- **Planned goal reward**: "Stock the watch-house for winter" has the planned action "Winter feast at the watch-house".
- **Spell swap**: Tilda is Cleric level 2 and has one open cantrip swap.
- **GM pins**: the game master has four pinned links on the club home.
- **Sheet extras**: Aria has a Passive Perception adjustment. Tilda has a History skill mark. Every demo character except Tilda is linked to a species option, so Tilda is the one pending custom value.
- **Favorites**: Aria favorites her Rope and The Rusty Lantern shop.
- **Enchanted item**: Borin Stonefist holds a "Longsword +1", so the remove-enchantment list at a shop has a row.
- **Deactivated member**: Dana (`dana@example.com`) left the club, so the People list shows a "Deactivated" state. The demo site does not seed her.
- **Retired item**: the "Faded guild token" is retired and no shop, quest or kit uses it. Wren holds one.
- **Pending proposals**: the demo agent has a pending `quest_create` ("Wolves on the Ridge"), a pending `rotation_create` ("Summer season" for The Rusty Lantern), and eight pending starting equipment proposals — one per starting equipment kind. It also has a pending loot parcel ("Shrine offering"), a pending location ("Fisher's Hut") and a pending tile visit for Aria and Borin.
- **Member with no character**: Cara (`cara@example.com`) has no character, so her home page shows the welcome card with the next session and the Yes, Maybe and No buttons.
- **Upcoming action**: the downtime action "Help with the harvest" starts in ten days, so its page shows the start day.
- **Sent-back update**: Bob also guest-GMs a "West ridge" table at Ruins of Karth. The GM sent its update back with a note.

### Trying the MCP endpoint

`seed_demo` also creates a local agent token and a pending batch. To try it with the MCP Inspector:

1. Run `npx @modelcontextprotocol/inspector`.
2. Set the transport to **Streamable HTTP** and the connection type to **Via Proxy**.
3. Set the URL to `http://localhost:8000/mcp/demo`.
4. Add the header `Authorization: Bearer wm_demo_local_token_change_me`.
5. Connect and call the `whoami` tool.

Each club has its own URL, `/mcp/<club-slug>`. It is shown on the club's Agent connections page. Sign-in from that URL is set to that club, and only a token of that club works on it. Plain `/mcp` still works for any club. A client that reuses one client id for two club URLs keeps only the newest club connection. Site feedback tokens belong to no club and stay on `/mcp`.

The demo token is for local use only and must never exist on a hosted site. OAuth sign-in also works: pick **OAuth** in the Inspector, add no header, then sign in and approve a club where you are a game master.

The demo club has eight pending starting equipment proposals, one per starting equipment kind. The starting equipment MCP tools are:

- `list_starting_equipment(template="")` — read a template's class entries, background entries, level grants and magic entitlements.
- `propose_starting_class_entry` / `propose_starting_class_entry_remove` — replace or remove a class entry.
- `propose_starting_background_entry` / `propose_starting_background_entry_remove` — replace or remove a background entry.
- `propose_starting_level_grant` / `propose_starting_level_remove(table="coins"|"magic")` — set or remove a level band's coins and coin bag.
- `propose_starting_magic_entitlement` / `propose_starting_magic_remove` — set or remove a magic band's rarity counts.

The enchantment MCP tools are:

- `list_item_tags` — read the club's item tags.
- `list_enchantments` — read the club's enchantments.
- `propose_enchantment` — create an enchantment.
- `propose_enchantment_update` — change an enchantment.
- `propose_enchantment_retire` — retire an enchantment.
- `propose_enchanted_item` — create an item from a base item plus an enchantment.

`propose_item` and `propose_item_update` take `tags`. `propose_shop_stock` takes `enchantment_lines` and base plus enchantment stock lines. `propose_awards` lines take `base_item_id` plus `enchantment_id`. `propose_bundle` takes `enchantments`, `enchantment_updates`, `enchantment_retires` and `enchanted_items`. No tool enchants or strips an item a character holds.

### Site feedback token

A site admin creates a site feedback token on the **Site feedback** page, under **Agent tokens**. The token belongs to no club and expires after 90 days. It works on the same `/mcp` URL. It can call only these tools:

- `list_site_feedback` — list feedback, filtered by status and kind.
- `get_site_feedback` — read one item with its status history.
- `set_site_feedback_status` — set open, handled or closed, with a note and an optional link.
- `whoami` and `describe_mcp` — show what the token can do.

## Credits

Spell names, levels and schools come from the System Reference Document 5.2.1 (“SRD 5.2.1”) by Wizards of the Coast LLC, used for the spell scroll import. No full spell text is stored.

Class, species, background, subclass and feat features (names, levels and short summaries) come from the SRD 5.2.1 for the 2024 rules and from the SRD 5.1 for the 2014 rules.

This work includes material from the System Reference Document 5.2.1 (“SRD 5.2.1”) by Wizards of the Coast LLC, available at https://www.dndbeyond.com/srd. The SRD 5.2.1 is licensed under the Creative Commons Attribution 4.0 International License, available at https://creativecommons.org/licenses/by/4.0/legalcode.

This work includes material taken from the System Reference Document 5.1 (“SRD 5.1”) by Wizards of the Coast LLC and available at https://dnd.wizards.com/resources/systems-reference-document. The SRD 5.1 is licensed under the Creative Commons Attribution 4.0 International License available at https://creativecommons.org/licenses/by/4.0/legalcode.
# Trigger CI
 
 
# CI trigger
