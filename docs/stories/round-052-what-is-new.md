## Round 52: what is new (2026-12-14)

**U316 Read what is new from the version number.** As a user, I want to click the version number in the footer and read what is new, so I know which features were added. *(accounts)*
- The footer version links to a changelog page, grouped by version with its release date, newest first. The running version is marked.
- Each entry is one or two plain sentences about what a person can now do. Entries for game masters or club admins only are marked.
- Readable signed in or out. It shows no club data and nothing secret. It fits 390 and 1280 wide.

**U317 The changelog stays current by itself.** As a maintainer, I want one source for the changelog that gets its versions without manual edits. *(core, deploy)*
- Entries are files in `changelog/entries/`, with past releases in `changelog/past_releases.toml`. The page and the MCP tool both read them through `core.changelog`. Nothing calls GitHub at run time.
- A change that users or agents can see adds its entry in the same PR (AGENTS.md).
- At deploy, `python -m core.changelog stamp --tag vX.Y.Z` gives each entry the first tag that added it. A stamp failure only warns. Unstamped entries show as "Not released yet".

**A68 Agent reads what is new.** As an agent, I want to read the changelog through MCP, so I can use new features when I propose things. *(agent_access)*
- A read-only tool returns the same entries, optionally only those since a given version, paged like other list tools.
- Entries that change what an agent can propose name the tool or field that changed.
- `whoami` and `describe_mcp` report the current version and point to the changelog tool.

**U318 A shop's buy mode and buy list.** As a club admin, I want to set what a shop buys, so a specialist shop only takes what suits it, and can pay well for things it never sells. *(shops)*
- Each shop has one buy mode. Everything (default) buys any item at its buy %, as today. Whitelist only buys only items on its buy list; stocked items are not included unless also listed, and an empty list buys nothing. Stocked only buys only items the shop also sells; a sold-out item still counts.
- The buy list is kept apart from stock. Each entry is an item with an optional buy % override. A shop with a buy list and no stock works. Changing the mode never deletes entries or stock overrides.
- The buy % comes from the buy list entry, else the stock override, else the shop default. The list is used only in Whitelist only mode.
- The server refuses a refused item in every way of selling: the sell modal, selling one item, selling several, and selling junk from the shop page and from the dashboard. Player shops do not change.

**U320 See what a shop will buy.** As a player, I want to see what a shop will buy, so I do not try to sell something it refuses. *(shops)*
- On the shop page, "Your inventory" shows only items the shop will buy, with no Sell button on the rest. A line such as "3 items this shop won't buy are hidden" shows whenever any are hidden.
- Sell junk on the shop page offers only junk the shop buys and says how many were left out. When the shop buys none, it says so and hides the Sell button.
- Prices shown use the same buy % as the sale.
- It fits 390 and 1280 wide.
- "Sell junk" from the character sheet lists only open shops that buy at least one junk item. Each shop shows the junk it won't take, and a line says how many open shops buy none of it. When no open shop buys any, it says so. With one such shop it opens that shop's Sell junk at once.
- The dashboard quick action sells to the best open shop that buys at least one junk item, and says how many items were left out.

**U319 Buy list by item tag, with bulk tagging.** As a club admin, I want a buy list entry for an item tag, so a jeweler can take every gem with one entry instead of 53. *(shops, items)*
- A buy list entry can be an item tag (club item tags, U204), with an optional buy % override. It covers every item with that tag, including items tagged later. Tags match, never the free-text traits field.
- The buy % is the item entry, else the tag entry (the highest if several match), else the stocked item's override, else the shop default. Tag entries count only in Whitelist only mode.
- A retired tag is ignored for matching and its entry is kept.
- The shop form can add and remove tag entries.
- Bulk tagging: in the item catalogue, select several items (for example everything matching a search) and add a tag to all of them at once. Only people who can edit items.
- Shop departments use the same tags, so a "Gem" tag serves both. Works at 390 and 1280 wide.

**A72 Agents set a shop's buy mode and buy list.** As a game master's agent, I want to set a shop's buy mode and buy list, so I can propose specialist shops. *(agent_access, shops)*
- `propose_shop` and bundle shops accept the buy mode and buy list entries (items by id or bundle temp id, tags by name, optional buy %).
- `propose_shop_stock` can change the mode and buy list of an existing shop (add, change, remove).
- `get_shop` returns the mode and the buy list.
- `validate` checks them and reports all problems.
- Admin review shows before and after. Nothing applies until approved. Undo restores the earlier mode and list.
- `describe_mcp` documents it.
- Buy list entries name an item by id (or bundle temp id) or a tag by name, with an optional buy %. `propose_shop_stock` adds, changes and removes entries by item id or tag name.

**U321 Buy mode and buy list on the shop form.** As a club admin, I want to choose a shop's buy mode and manage its buy list on the shop form, so I can set up specialist shops. *(shops)*
- The shop form has a Buy mode choice: Everything, Whitelist only, Stocked only (U318).
- A saved shop shows its buy list. Items are added and removed with the shared item picker, each with an optional buy %. An entry without a buy % shows that the default applies: the stock line's buy %, else the shop's buy %.
- An item can be on the list once. Items of another club and retired items cannot be added. A retired item's entry stays and is marked.
- Changing the mode keeps every entry. When the mode is not Whitelist only, the form says the list is kept but not in use. In Whitelist only mode with an empty list, it says the shop buys nothing.
- The stock table's Buy price uses the same rules as a sale, and says when the shop will not buy an item.
- It fits 390 and 1280 wide.

