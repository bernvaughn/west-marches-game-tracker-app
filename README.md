# Downtime Market: Shopping List and Infrastructure Plan

Downtime Market is a game tracker for West Marches style D&D clubs.

Plan written 2026-11-09 and re-checked against the full scope on 2026-11-10. Prices come from DigitalOcean's own docs where noted and otherwise from third-party summaries; confirm them on the signup page.

Scope has since grown to a dozen Django apps (see [Django apps](#django-apps)), clubs, maps, quests, printing, and a donate button. The cost and infrastructure sections below were re-checked against that scope; the plan still fits one $6 Droplet. The app sends email through Resend (see [Sending email](#sending-email)). User stories are in [docs/USER_STORIES.md](docs/USER_STORIES.md), and a plain-language outline of the records is in [docs/DATA_MODEL.md](docs/DATA_MODEL.md).

## Run locally

```bash
uv sync
uv run python manage.py migrate
uv run python manage.py seed_demo
uv run python manage.py runserver
```

Static URLs carry `?v=<content hash>` automatically, so edited CSS and JS show up without a hard refresh. Runserver and the tests need no `collectstatic`; production still runs it so Caddy can serve the files from `staticfiles`.

Open http://127.0.0.1:8000/ and sign in with a demo login. The command `seed_demo` prints a one-time password for all demo accounts at the end of its output (look for `Password for all:`).

| Email | Role |
| --- | --- |
| `admin@example.com` | Site admin |
| `gm@example.com` | Club admin and game master |
| `alice@example.com` | Player (Aria Windrunner) |
| `bob@example.com` | Player (Borin Stonefist) |

Run the checks with `uv run pytest` and `uv run ruff check`.

The browser console guard is slow and needs Chromium, so `uv run pytest` skips it.
Run it with `uv run playwright install chromium` once, then `uv run pytest -m browser`.
For a list of problems per page, run `uv run python scripts/console_sweep.py`.
For the UI audit, `uv run python scripts/screenshots.py --audit --out <dir>` captures every page at 1920, 1280, 768 and 390 px (see the Method section of `docs/design/AUDIT-2.md`).

## Deploying

The app runs on one Droplet behind Caddy and gunicorn, with nightly SQLite backups. See [docs/DEPLOY.md](docs/DEPLOY.md) for server setup, the first deploy, releases, rollback, backups, and restore.

## New clubs

The site admin "new club" form seeds each new club.
It seeds the XP table, the character options and the club admin.
The club admin gets a temporary password.
It also seeds the default item catalogue (167 items).
It also seeds an active "2024 D&D Default" starting equipment template.
Each "X or Y" option of the 2024 PHB is a choice group in that template.
All 12 classes have choice groups, and so do the Artisan, Entertainer and Soldier backgrounds.
A claim grants the first option of each group.
The seven standard starting packs are containers with their PHB contents, so a character can open them.
Coin bags are containers with a coin range (min, max, optional round-to step) instead of slots; opening one rolls an amount and adds a coin line to the ledger.
It also seeds a General Store run by Mabel Packwell (a halfling grocer) on the main street,
stocked with all basic adventuring gear at 100%/75% buy/sell.
It does not seed characters, quests, maps, downtime actions or messages.
The GM creates those.
A new club also gets 8 stacked gear items (Arrows, Crossbow Bolts, Firearm Bullets,
Sling Bullets, Needles, Caltrops, Ball Bearings and Spikes, Iron) as bundle lines in
the General Store, and starting ammunition in units. The GM still converts other
items on the convert page or with `uv run python manage.py convert_to_stacked --club <slug>`.
Existing clubs can run `uv run python manage.py seed_starting_equipment --club <slug>` to
get the current catalogue and template, then `uv run python manage.py convert_seeded_bundles --club <slug> --apply`
to convert seeded bundle items to stacked items (it is a dry run until `--apply`).
The sibling `uv run python manage.py rename_seeded_items --club <slug>` command brings an existing
club's item names up to the current seed (dry run by default; add `--apply`); it ships in a
sibling story and is documented in docs/DEPLOY.md.
A plain `seed_starting_equipment` run configures the packs but leaves an existing template
unchanged; add `--force` to upgrade an existing template to the choice groups
(`--force` replaces admin edits to the default template's lines and coins).
To configure the packs only, run `uv run python manage.py seed_pack_containers --club <slug>`.
To add the General Store to an existing club, run `uv run python manage.py seed_general_store --club <slug>`.

Item weights from the SRD and gear lists are set on catalogue and General Store items
when a new club is created. Existing clubs can backfill missing weights with
`uv run python manage.py seed_item_weights --club <slug> --apply` (dry run without `--apply`),
or `seed_item_weights --all --apply` to backfill every club at once.
See [DATA_MODEL.md](docs/DATA_MODEL.md#what-a-new-club-is-seeded-with).

## Demo data

`seed_demo` runs `seed_starting_equipment --force`, so the demo template always has the choice groups and the packs are containers.
It also creates "Tilda Brightwater", a level 1 Cleric owned by bob@example.com.
She holds one unopened Priest's Pack and has not claimed her starting equipment.

Additional demo data:
- **Sessions**: "The Goblin Caves" (9 days ago, with recap), "Ruins of Karth" (2 days ago), plus two upcoming sessions. RSVP and attendance rows exist so the wrap-up panel and Last session card show.
- **Stacked items**: Parchment (sheets) and Hempen cord (feet) in the catalogue.
- **Bundle shop lines**: The Rusty Lantern sells Parchment in bundles of 10 (unlimited) and Hempen cord in bundles of 50 (qty 4).
- **Unit holdings**: Aria Windrunner holds 25 sheets of Parchment and 40 ft of Hempen cord.
- **Junk mark for units**: Aria has 5 sheets of Parchment marked for sale.
- **Item note**: Aria has a note on her Rope.
- **Quest with unit requirement**: "Maps for the Cartographer" needs 10 sheets of Parchment.
- **Pending downtime point request**: Bob requested 1 point for Borin (navbar indicator demo).
- **Magic starting option**: Moonstone amulet is available for starting equipment requests.
- **Pending starting equipment request**: Tilda has a pending request for the Moonstone amulet.
- **Level-up-ready character**: Wren Thistledown is level 2 with 1,000 XP, so her sheet and dashboard show the "Level up ready" badge (U135).
- **Partial quest progress**: Borin Stonefist holds one Wolf pelt, so "Pelts for the Tanner" shows 1 of 3 on the quest board (U136).
- **Pending whitelist entry**: newplayer@example.com is on the demo club whitelist, so the People page whitelist is not empty (U133).
- **Site feedback**: Alice filed a bug report about tooltip flicker on mobile.
- **Item weights**: Rope, Torch, Longsword and demo-only items (Healing potion, Wolf pelt, Moonstone amulet, Parchment, Hempen cord) have weights. The demo club counts coin weight toward carrying weight.
- **Coin bag**: Coin purse (5 gp to 50 gp, rounded to 5 gp) is a container with a coin range.
- **Carrying capacity override**: Borin Stonefist has a manual capacity of 300 lb.
- **Dead character**: Garrick Ashdown (Bob's level 3 Fighter) died 10 days ago; the Fallen page and memorial show him.
- **Archived character**: Pip Quickfoot (Alice's level 1 Rogue) is archived; the archive list shows her.
- **Player-written items**: Aria's "Grandmother's locket", Wren's and Borin's "Lockpicks" (grouped for merge review), Borin's "Whetstone". One notice for Alice about a promoted item.
- **Club mail settings**: Contact email is gm@example.com for the "message the admins" feature.
- **Proposed changes**: One of each kind (item_create, item_update, item_retire, downtime_action_create, shop_stock_update, feature_request, bundle, shop_create), one approved (feature_request), one rejected (item_retire), one bundle with children.
- **Quest statuses**: "Torches for the Watch" (limited, 3 max completions, ready for Aria), "Rats in the Cellar" (ended 5 days ago), "Midwinter Lanterns" (starts in 10 days).
- **Award notice for Bob**: GENERIC PlayerNotice about a Wolf pelt award.

`seed_demo` is safe to run more than once.

## Running targeted tests

The full test suite (1700+ tests) can take several minutes. For faster feedback during development, run targeted subsets:

### By test file
```bash
# Character selection and preview tests (includes tooltip/preview tests)
uv run pytest player_characters/tests/test_selection.py -v

# Character sheet tests
uv run pytest player_characters/tests/characters/test_sheet.py -v

# Tooltip tests
uv run pytest player_characters/tests/characters/test_u71_tooltips.py -v

```

### By keyword
```bash
# Tests matching "preview" (character preview tooltips)
uv run pytest player_characters/tests/test_selection.py -k "preview" -v

# Tests matching "tooltip"
uv run pytest -k "tooltip" -v
```

### By user story marker
```bash
# Story S3 (character preview tooltips)
uv run pytest -m "story(S3)" -v

# Story U24 (character selection)
uv run pytest -m "story(U24)" -v

# List all available story markers
uv run pytest --collect-only -q | grep "story(" | head -20
```

### Browser (Playwright) tests
Browser tests require Chromium and are marked with `@pytest.mark.browser`.

On the CodeHerder agent machine, a shared Chromium installation is used automatically:
- **Shared browser path:** `/opt/playwright-browsers` (Chromium 1254, tied to the Playwright version in `uv.lock`)
- **Shared libraries:** `/opt/chrome-libs/root/usr/lib/x86_64-linux-gnu`

The helper `scripts/browser_env.py` detects these folders and sets `PLAYWRIGHT_BROWSERS_PATH` and
`LD_LIBRARY_PATH` automatically. You do not need to set any environment variables on the agent.

**One-time setup (for local development):**
```bash
# Install Chromium to a writable directory
mkdir -p pw-browsers
PLAYWRIGHT_BROWSERS_PATH=./pw-browsers uv run playwright install chromium
```

**Run browser tests (agent machine - no setup needed):**
```bash
# Run all browser tests
uv run pytest -m browser -v

# Run specific browser test file
uv run pytest -m browser shops/tests/test_favorites_browser.py -v

# Run specific browser test
uv run pytest -m browser shops/tests/test_favorites_browser.py::test_my_shops_filter_buy_flow -v

# Run console sweep (checks all pages for JS errors)
uv run python scripts/console_sweep.py

# Run screenshot audit
uv run python scripts/screenshots.py --audit --out /tmp/shots
```

**Run browser tests (local development - with your own browser):**
```bash
PLAYWRIGHT_BROWSERS_PATH=./pw-browsers uv run pytest -m browser -v
PLAYWRIGHT_BROWSERS_PATH=./pw-browsers uv run python scripts/console_sweep.py
```

**Mobile viewport testing:**
The browser tests include mobile viewport checks (390px). To run only mobile-related tests:
```bash
uv run pytest -m browser -k "mobile or 390" -v
```

**Refreshing the shared browser (owner only):**
When the Playwright dependency changes (see `uv.lock`), the owner must refresh the shared copy:
```bash
# Install to a temporary location
PLAYWRIGHT_BROWSERS_PATH=/tmp/pw-browsers uv run playwright install chromium
# Copy to the shared folders (requires write access to /opt)
cp -r /tmp/pw-browsers/chromium-* /opt/playwright-browsers/
# The chrome-libs folder is updated separately if needed
```
The shared copy is tied to the Playwright version in `uv.lock` (currently Chromium 1254).

**Manual override:**
Setting `PLAYWRIGHT_BROWSERS_PATH` or `LD_LIBRARY_PATH` yourself always takes precedence over
the automatic detection.

### Agent access

`seed_demo` also creates a local agent token and a pending batch, so you can try the MCP endpoint with the MCP Inspector:

1. Run `npx @modelcontextprotocol/inspector`.
2. Set the transport to **Streamable HTTP**.
3. Set the URL to `http://localhost:8000/mcp` and the connection type to **Via Proxy**.
4. Add the header `Authorization: Bearer wm_demo_local_token_change_me`.
5. Connect, then call the `whoami` tool.

The demo token is for local use only. It must never exist on a hosted site.

OAuth sign-in also works, with no secret to copy. In the Inspector pick **OAuth** and add no header. The Inspector finds the endpoints from `/.well-known/oauth-protected-resource/mcp`, registers itself, and sends you to the site. Sign in, pick one club where you are a game master, and approve. Access tokens last one hour and refresh on their own. Revoke the connection on the connections page and its tokens stop working.

## Summary

Run the app on one $6/month DigitalOcean Droplet with Django and SQLite; with backups the bill is about $7.20/month, and nothing in this plan scales on its own. The larger scope changes the bill little: storage and traffic stay tiny, and the one real gap is that DigitalOcean blocks outgoing email, so the app is designed to send no email.

The app lets game masters (GMs) assign money to player characters, and lets players spend it on shop items between sessions. The game master changes the shop's items and prices between sessions. When a limited-quantity item sells out, it disappears for every other player within a few seconds.

## What to buy

Buy one Basic Droplet with 1 GiB of RAM at $6/month, add backups if you want them, and a domain name (needed for agent access).

| Item | Cost | Needed? | Notes |
| --- | --- | --- | --- |
| DigitalOcean Droplet, Basic, 1 GiB RAM | $6/month | Yes | 1 vCPU, 25 GB SSD, about 1 TB of outbound transfer included ([plan list](https://www.temperstack.com/plans/digitalocean/)) |
| Automatic Droplet backups | about $1.20/month (20% of the Droplet price) | Optional | Weekly backups ([cost example](https://www.activepieces.com/blog/digitalocean-pricing-plans-and-real-costs-in-2026)) |
| Domain name | about $10-15/year | Yes, for agent access | Approximate, not looked up; lets Caddy get a free HTTPS certificate automatically, and agents need a public HTTPS address to connect |
| Email-sending service | $0 | No | Resend, free tier is enough for about 20 players; see [Sending email](#sending-email) |
| Django, SQLite, htmx, gunicorn, Caddy | $0 | Yes | All free, open-source software |

Total: $6/month for the server alone, or $7.20/month with backups, plus the domain. DigitalOcean's docs confirm weekly backups cost 20% of the Droplet price ([backups pricing](https://docs.digitalocean.com/products/backups/details/pricing/)). A $4 Droplet with 512 MiB RAM also exists ([price list](https://kuberns.com/blogs/digitalocean-pricing/)), but 1 GiB leaves room for gunicorn, Caddy, and the nightly backup running together, so this plan stays at $6.

Do not buy a managed database (about $15/month), a load balancer (from $12/month), or Spaces object storage (from $5/month); SQLite on the Droplet replaces all three ([add-on prices](https://diyai.io/ai-tools/hosting/digitalocean-pricing/)).

## Tentative architecture

The app is a plain Django site: game masters and players use server-rendered pages with small htmx fragments, and everything is stored in one SQLite file. The first diagram showed only the shop; the architecture is unchanged for the larger scope.

```mermaid
flowchart LR
    B["Browsers<br/>GM and players<br/>htmx, every 5s"] --> C
    subgraph D["One DigitalOcean Droplet, $6/month"]
        C["Caddy<br/>HTTPS certificates"] --> G["Django (gunicorn)<br/>all apps"] --> S[("SQLite<br/>one database file")]
    end
    S --> O["Offsite copy<br/>nightly backup of the file"]
```

Browsers talk only to Caddy; the one outbound copy is the nightly backup.

The records for every app are outlined in [docs/DATA_MODEL.md](docs/DATA_MODEL.md); the original sketch (character, item, transaction) has grown into clubs, catalogues, shops, a ledger, quests, and maps.

How the larger scope fits this architecture:

- **Purchases and sales** stay single database transactions: check stock and balance, then write ledger rows. When two players click Buy on the last item together, the second gets an "already sold" message.
- **Live updates** refresh a fragment when the page loads and after the player's own purchase or sale; there is no background timer. The map and character sheets load once and refresh on demand.
- **Printing** (item cheat sheets, maps) uses ordinary web pages with a print stylesheet and the browser's own print dialog. Do not add server-side PDF generation; it needs more memory than this Droplet should spare.
- **The map** can grow forever, but only tiles with something on them are stored, so storage and rendering depend on what exists, not on how far the map extends. Show only the part of the map in view.
- **SQLite** should run in write-ahead mode so reads do not block the occasional write, which is fine at this scale: writes are short and come from a handful of people.

## Django apps

These are the 12 project apps installed in `INSTALLED_APPS` today. Most of their data belongs to a single club. The exceptions: user accounts in `accounts` are site-wide, and `core` holds no data.

| App | What it holds |
| --- | --- |
| `accounts` | User accounts, each club's email whitelist, who holds which permission in which club, and messages to club admins (a separate messaging app may make sense later) |
| `character_options` | Each club's lists of species, classes, and backgrounds that players pick from on a character sheet |
| `player_characters` | The characters players play as (a player can have several; game masters can have them too): sheet details (the six ability scores default to blank until the player chooses them; class, species), coins, owned items |
| `items` | Each club's item catalogue: names, descriptions, traits and other details, and prices |
| `core` | Shared service base classes (transaction handling and same-club checks) used by the other apps; no models |
| `shops` | Named shops and shopkeepers, their rotating and fixed inventories (a stock amount of items from the club's catalogue), shop rotations (open and close dates only; inventory and stock stay with the shop), and buying and selling at percentages of an item's value, with per-item overrides |
| `ledger` | The history of every gain or loss of items or coins for a character, each with a note and a date |
| `map` | Basic hex maps with no art (a club can have several), drawn with plain colors and symbols; which players have visited which tiles; and encounters and locations on those tiles |
| `quests` | Small side quests, such as gathering items during a session and trading them in for a reward or more money |
| `downtime` | Downtime points and actions characters spend between sessions, with requests, results, and entries |
| `agent_access` | OAuth sign-in (`django-oauth-toolkit`) and the MCP endpoint at `/mcp`: a game master's AI agent can propose awards from session notes, read the club's shops, and propose new ones. The game master reviews and confirms awards on the site. Club admins approve, reject, and undo proposed shops (the app is not named `mcp`, which would clash with the `mcp` Python package) |
| `starting_equipment` | Starting equipment templates by class and background, with choice groups, packs, and coins for new characters |

All data belongs to a club (a group of people and their game data), and one club never sees another's. Stories exist for all the apps. A site admin runs the whole site; inside a club, admin and game master are separate permissions that one account can hold together. Each club has its own item catalogue, so clubs can add their own homebrew items. The `items` app defines items; the `shops` app only holds inventories that point at a club's catalogue (a shop sees only its own club's items) and handles buying and selling. Loot and quests use the same catalogue. Coins are stored as copper and shown as copper, silver, gold, and platinum. The `ledger` app records every gain or loss of items or coins for a character with a note and a date, such as `traded to <character name>` or `awarded by <game master name>`.

Later: a `lore` app is out of scope for now. The world notes in the [dnd-world-keeper](https://github.com/bernvaughn/dnd-world-keeper) repo should eventually live in this app instead of that separate repo.

## Sizing check

Rough estimates for the full scope, not measurements. Nothing has been load-tested.

- **People.** Assume up to 50 people logged in at once, far more than a few game tables.
- **Traffic.** Pages refresh on load and after the player's own purchase or sale; there is no background shop-stock polling, so outbound transfer is driven by page views, not a 5-second timer.
- **Server load.** Those 50 people make at most about 10 requests per second. One vCPU running a few gunicorn workers should handle that when each request takes tens of milliseconds, which a small query against SQLite normally does.
- **Storage.** A ledger row is a few hundred bytes. Even 100,000 rows is tens of megabytes against the 25 GB disk, and the database file stays small enough to copy offsite nightly in seconds.
- **Backups.** Weekly Droplet backups are billed by Droplet price, not data size, so they stay at about $1.20/month.

When to look again: many clubs at once (hundreds of regular users), long-lived live updates for everyone, or a feature that serves files or images. Any of those may call for the $12 Droplet, still a fixed price.

## Sending email

DigitalOcean blocks outgoing mail on ports 25, 465, and 587 on all Droplets and recommends a third-party email service ([DigitalOcean docs](https://docs.digitalocean.com/support/why-is-smtp-blocked/)); the account's support replies say the block can't be lifted. Some providers offer another port, such as 2525, or an HTTPS API, which are not blocked ([Ghost's guide](https://docs.ghost.org/faq/digitalocean-smtp-blocked)).

**Decision (updated 2026-11-21): send email through Resend's HTTPS API.** This replaces the earlier "no email for now" decision. The uses are a welcome link for new accounts, password reset links, and session reminders with RSVP links (stories E1-E9). Email is never required: admins can still hand out temporary passwords and reset passwords by hand. The Resend key goes in `/etc/downtime.env` as `RESEND_API_KEY`, with `EMAIL_FROM` on a domain verified in Resend. The key never goes in code or logs.

Do not run your own mail server on the Droplet.

### Configuration

Add these to `/etc/downtime.env`:

```
RESEND_API_KEY=re_...           # From Resend dashboard
RESEND_WEBHOOK_SECRET=whsec_... # From Resend webhook settings
EMAIL_FROM="Your Club <noreply@yourdomain.com>"
```

`RESEND_API_KEY` enables sending. Without it, email is disabled (or uses console backend in DEBUG).
`RESEND_WEBHOOK_SECRET` is required for the bounce/complaint webhook.
`EMAIL_FROM` must use a domain verified in Resend.

### Running mail jobs

The app uses a single systemd timer that runs every minute:

```bash
# Install the service and timer
sudo cp deploy/downtime-mail.service /etc/systemd/system/
sudo cp deploy/downtime-mail.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now downtime-mail.timer
```

This runs `run_mail_jobs` which:
1. Sends due queued emails (`send_queued_email`)
2. Runs all registered mail jobs (reminders, etc.)
3. Records each job run in the `JobRun` table

### Manual commands

```bash
# Send queued emails now
uv run python manage.py send_queued_email

# Run all mail jobs (sending + registered jobs)
uv run python manage.py run_mail_jobs

# Send a test email to verify configuration
uv run python manage.py send_test_email you@example.com
```

### Retry behavior

- Failed sends are retried 3 times with exponential backoff: 1 min, 5 min, 30 min
- After 3 failures, the message is marked `failed` with a plain-text reason in `last_error`
- Email payloads (body content) are deleted after successful send or final failure
- Expired payloads (older than 24 hours) are deleted by `send_queued_email`

### Security

- The API key is never logged, printed, or stored in the database
- `last_error` contains only a short error code and message (max 200 chars), never the key
- Webhook endpoint validates Svix signatures using `RESEND_WEBHOOK_SECRET`

## Agent access (MCP)

Propose-then-confirm for everything in the first version, with map updates from notes coming soon. Stories A1 to A7 and A9 to A14 are in [docs/USER_STORIES.md](docs/USER_STORIES.md).

MCP is an open standard that lets an AI agent call named actions ("tools") on another program. The app serves an MCP endpoint at `/mcp` over HTTPS, and a game master's agent connects to it, looks up characters and catalogue items, and proposes awards from session notes. The game master confirms the batch on the site before anything is applied.

### Tool list and read-only hints

Every tool declares whether it reads or writes. Read tools have `readOnlyHint=true` and can be called freely; write tools (`propose_*`, `update_pending_proposal`) require a human to approve the resulting proposal before anything changes.

| Tool | Read/Write | Description |
| --- | --- | --- |
| `whoami` | Read | Current club, user, connection |
| `list_characters` | Read | List characters in this club |
| `search_items` | Read | Search item catalogue |
| `list_quests` | Read | List quests |
| `get_quest` | Read | Get a single quest |
| `get_item` | Read | Get a single item |
| `get_batch` | Read | Get a proposed award batch |
| `list_proposed_items` | Read | List legacy proposed items |
| `list_proposed_changes` | Read | List proposed changes for this connection |
| `list_downtime_actions` | Read | List downtime actions |
| `get_downtime_action` | Read | Get a single downtime action |
| `list_shops` | Read | List shops |
| `get_shop` | Read | Get a single shop with stock |
| `search_site_features` | Read | Search site features and MCP tools |
| `describe_mcp` | Read | Describe server tools, kinds, limits |
| `validate` | Read | Validate a proposal payload without writing |
| `propose_awards` | Write | Propose a batch of awards |
| `propose_item` | Write | Propose a new catalogue item |
| `propose_item_update` | Write | Propose an item update |
| `propose_item_retire` | Write | Propose retiring an item |
| `propose_downtime_action` | Write | Propose a new downtime action |
| `propose_downtime_action_update` | Write | Propose a downtime action update |
| `propose_downtime_action_retire` | Write | Propose retiring a downtime action |
| `propose_shop` | Write | Propose a new shop |
| `propose_shop_stock` | Write | Propose shop stock changes |
| `propose_feature_request` | Write | Propose a feature request |
| `propose_bundle` | Write | Propose a bundle of items, shops, stock, action |
| `update_pending_proposal` | Write | Update a pending proposal's payload; bundles accepted (children matched by temp id) |

### Proposed shops

- **Tools.** `list_shops` and `get_shop` read the club's shops, including stock rows. Both are read only. `propose_shop` proposes a new shop; nothing exists until a club admin approves it.
- **Flow.** Propose, review on the site, approve or reject, undo. A pending proposal can be approved or rejected. An approved shop can be undone only while it is untouched.

### Proposed shop stock updates

- **Tools.** `propose_shop_stock` proposes add/change/remove line actions on an existing shop's stock. Arguments: `shop_id`, `lines` (array of `{action, item_id?, stock_id?, bundle_units?, quantity?, sell_percent?, buy_percent?}`), optional `note` and `idempotency_key`.
- **Flow.** Same as proposed shops: propose, review on the site, approve or reject, undo. Approved changes are applied to the shop's stock in one atomic transaction with re-validation. Undo removes added lines, restores before-values for changed lines, and restores removed lines — but refuses if the stock was edited, deleted, or recreated after approval.
- **Validation.** Unknown or retired items are rejected. Duplicate item_ids within one proposal are rejected. Add requires new item_ids not already in stock; change/remove requires existing stock_ids. Stacked items require `bundle_units` > 0; non-stacked items require `bundle_units = 1`. Percent values must be 0–1000. At most 50 lines per proposal. Quantity/sell/buy of 0 normalizes to None (unlimited). Idempotency keys prevent duplicate proposals.
- **Limits.** At most 20 pending stock-update proposals per connection.

```mermaid
flowchart LR
    accTitle: Propose, review, approve, reject, undo a shop
    Agent["Agent over MCP"] -->|propose_shop| Pending["Proposed change: pending"]
    Pending -->|Club admin approves| Approved["Shop created: approved"]
    Pending -->|Club admin rejects| Rejected["No shop: rejected"]
    Approved -->|Club admin undoes| Reversed["Shop deleted: reversed"]
```

- **Who approves.** Club admins only. A game master or player gets 403 on the review pages.
- **Limits.** Shop name: 200 characters. Description and keeper text: 5000 characters each. Agent note: 2000 characters. Sell and buy percents: 0 to 1000. At most 20 pending shop proposals per connection.
- **Undo.** Undo deletes an untouched shop and refuses otherwise. It refuses if the shop was edited, has stock, rotations, favourites, or ledger entries, or is already gone. The app never deletes data that has history, so there is no Retire feature and no hidden flag.
- **Audit.** Every step is written to `TokenAuditLog`: `propose`, `approve`, `reject`, `undo`.

### Proposed downtime actions

- **Tools.** `list_downtime_actions` and `get_downtime_action` read the club's downtime actions, including their current status (live, upcoming, ended). Both are read only and club scoped. `propose_downtime_action` proposes a new action; `propose_downtime_action_update` changes named fields of an existing action; `propose_downtime_action_retire` sets an action's end date (retires it). Nothing exists or changes until a club admin approves it. Actions are never deleted.
- **Flow.** Propose, review on the site, approve or reject, undo. The review page shows a before and after table and warns if the action changed since the proposal.
- **Who approves.** Club admins only. A game master or player gets 403 on the review pages.
- **Validation.** Name is required and unique among active actions in the club (case-insensitive), 200 characters max. Description: 5000 characters max. Cost: 1 or more points. End date not before start date. Agent note: 2000 characters max. Unknown keys are rejected.
- **Limits.** At most 20 pending proposals per kind per connection. A repeat idempotency key or a repeat pending name returns the same proposal with `created: false`.
- **Undo.** Undo restores the snapshot (for create, deletes the new action if it has no entries) and refuses with a clear reason if the action was edited or used since, or has entries.
- **Audit.** Every step is written to `TokenAuditLog`: `propose`, `approve`, `reject`, `undo`.

### Proposed changes status

- **Tool.** `list_proposed_changes` lists the agent's own proposed changes in this club.
  Arguments: optional `status` (pending, approved, rejected, reversed, or all; default: pending),
  optional `kind` (shop_create, shop_stock_update, downtime_action_create,
  downtime_action_update, downtime_action_retire), and optional `limit` (1–100, default 25).
  Only changes from this agent connection are returned; other connections and other clubs are excluded.
- **Response.** Each row includes `proposed_change_id`, `kind`, `status`, `payload`, `before`, `applied`,
  `note`, `review_url` (link to the review page), `created`, and `decided` (approval/rejection/reversal
  timestamp, or null for pending).
- **Validation.** Invalid `status` or `kind` values are refused with a clear message listing the allowed
  values. `limit` is clamped to 1–100.
- **Scope.** Read only, club scoped, connection scoped. No private data is exposed.

- **Fits the plan.** Sign-in uses OAuth through `django-oauth-toolkit`, and the endpoint is served with the `mcp` package ([PyPI](https://pypi.org/project/mcp/)). No new server or paid service is needed. Each agent call is an ordinary short request, so the sizing in [Sizing check](#sizing-check) still holds. Avoid long-lived streaming connections, which would tie up gunicorn workers on one small CPU.
- **Spec moves quickly.** The MCP specification is dated and changes between revisions; the 2025-03-26 revision added OAuth 2.1 authorization and Streamable HTTP, and a later revision reportedly removed protocol sessions ([summary](https://www.getmaxim.ai/topics/mcp-gateway/mcp-specification)). Choose a library that tracks the current revision, and re-check before building.
- **Which agents.** Some game masters use Claude and some use Meta's Muse. Claude connects to a remote MCP server by URL as a custom connector, from Anthropic's cloud, and Claude's docs describe both OAuth sign-in and fixed request headers such as a bearer token, though one of Claude's own pages lists fixed headers as beta ([Claude custom connectors](https://claude.com/docs/connectors/custom), [Claude authentication](https://claude.com/docs/connectors/building/authentication)). Muse is less clear: Meta's documentation does not mention MCP in the consumer app, while several third-party guides show a remote server added as a custom connector over Streamable HTTP with OAuth sign-in, and Meta's coding agent supports MCP directly ([guide](https://anythingmcp.com/guides/clients/muse), [Meta Muse MCP summary](https://www.aiagentslibrary.com/blog/meta-muse-connectors/)). Treat Muse support as unconfirmed until tested with a real account.
- **Authentication.** Both can use OAuth sign-in, so the plan is OAuth with the game master's own app account as the sign-in step: they log in, pick a club, and approve. A fixed token is a fallback for agent software that cannot sign in.
- **A domain is now required.** Claude and Muse call the server from their own clouds, so the app needs a public HTTPS address ([Claude custom connectors](https://claude.com/docs/connectors/custom)). A bare IP address is not enough in practice; buy a domain.
- **Safety.** The agent only proposes; the game master confirms; the ledger stays append-only. The agent has the connecting game master's permissions in one club, cannot see player emails or messages, and its tool results are treated as data. Session notes and character text can contain instructions, and the confirm step is what keeps a stray instruction from changing anyone's coins. For proposed shops, a club admin — not the game master — approves, rejects, or undoes. A GM or player gets 403.

## Cost control

The monthly bill stays at the Droplet price plus backups unless you add resources or send more than the included outbound transfer. This is a pricing structure, not a hard stop: your card stays on file, so a billing alert is the safety net.

- Droplets are billed per second but never above the monthly price ([DigitalOcean pricing summary](https://www.usagepricing.com/blueprint/digitalocean)).
- The only usage-based charge on a plain Droplet is outbound transfer beyond the allowance, at $0.01 per GiB; inbound transfer is free, and 1,000 GiB of overage would cost $10 ([DigitalOcean community](https://www.digitalocean.com/community/questions/how-is-an-account-billed-if-it-goes-over-its-monthly-bandwidth-limit)). A text-only app for a game table should stay far below the roughly 1 TB included (see [Sizing check](#sizing-check)).
- Things that would add cost: extra Droplets, snapshots ($0.06 per GB per month), block storage volumes (from $10/month), and managed databases ([add-on prices](https://diyai.io/ai-tools/hosting/digitalocean-pricing/)).
- Safeguards: run exactly one Droplet, delete any snapshots you create, set an email billing alert in DigitalOcean's billing settings (confirm the exact option there), and glance at the invoice monthly.

## Risks and mitigations

The realistic risk is a lockout or a lost server, not a surprise bill, and an offsite copy of the database covers both.

| Risk | What happens | Mitigation |
| --- | --- | --- |
| Account lockout | DigitalOcean's automated checks sometimes lock accounts; one customer's services were shut down for about 24 hours in April 2026 ([community post](https://www.digitalocean.com/community/questions/two-unexplained-account-suspensions-missing-tickets-downgraded-support-plan-and-zero-accountability-digitalocean-we-need-to-talk)), and DigitalOcean has acknowledged an anti-fraud false positive ([incident update](https://www.plushcap.com/content/digitalocean/blog/an-update-on-last-weeks-customer-shutdown-incident)) | Complete any verification right away, pay invoices on time, and open a support ticket the moment a lock appears |
| Data loss | The whole app lives in one SQLite file on one disk | Copy the database every night using SQLite's own backup command (not a plain file copy while the app is writing) to somewhere outside DigitalOcean, such as your own computer or a free cloud storage account; keep the weekly Droplet backup too |
| Downtime | One server means updates and reboots are yours to handle | Players spend money between sessions, so short outages are tolerable; tell the group where to ask if the site is down |
| Locked-out people | With no email, forgotten passwords cannot be reset by the person | Club admins reset their members' passwords (when they administer all of that person's clubs); the site admin handles the rest (see [Sending email](#sending-email)) |

## Setup checklist and open questions

- [ ] Create a DigitalOcean account, finish any verification, and add a payment method
- [ ] Set an email billing alert
- [ ] Create one Basic Droplet (1 GiB RAM) in the region nearest your players, and turn on backups if you want them
- [x] Buy a domain and point it at the Droplet (`app.downtimemarket.com`, required for agent access)
- [ ] Install Python, Caddy and the app; run Django under gunicorn behind Caddy
- [ ] Set up the nightly offsite copy of the SQLite file and test restoring it once
- [ ] Create the first club, add its game masters and players to the email whitelist, and add the first campaign's characters

Open questions:

- How many clubs and regular players will use the app? Hundreds of regular users, rather than a few tables, would justify another look at sizing.
- Which domain name should the app use? — `app.downtimemarket.com`, with DNS pointing at the Droplet. A domain is needed for agent access.


