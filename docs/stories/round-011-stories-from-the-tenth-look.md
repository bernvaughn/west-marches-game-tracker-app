## Round 11: stories from the tenth look (2026-11-15)

Story numbers continue from U93. U94 replaces the public-only note in U93.

### Site-wide

**U94 A small footer on every page.** As the owner, I want a small footer on every page with copyright and credits, so the app carries its attribution everywhere. *(site-wide)*
- Every page, including club pages, has a small footer: "© 2026 Vaughn Bernard" and "Designed by Vaughn Bernard, built by CodeHerder". On desktop the copyright sits on the left and the credit on the right; on a phone they stack and centre. It stays small (about 12 px, muted text, a hairline rule above).
- "CodeHerder" links to https://codeherder.com/, with a self-hosted copy of the CodeHerder favicon as a small icon beside it (no request to a third-party site). The link text carries the name; the icon is decorative.
- The footer never prints: hidden on printed sheets, slips, item cards, loot cards and the map print.
- The copyright, credit, link and icon live in one footer partial, so they are easy to change or remove. Before release, the owner confirms the CodeHerder team is okay with the credit, link and favicon.
- This replaces the "Built with CodeHerder" note on public pages (U93).

### Items

**U95 Item details in a modal.** As anyone, I want to open an item's details from a small "i" icon beside its name, wherever the name appears, so I can check what an item does without leaving the page. *(items, site-wide)*
- The icon sits beside the item name in the shared item-name partial, so it appears in shops and stock, Your inventory, the character sheet, quests, downtime rewards, the ledger, consume, junk and sell confirms, the catalogue and the print pickers. The name itself is not a link.
- The modal shows the item's icon, name, rarity, magic item type (U91), value, description, traits and details, and for game masters and club admins the GM-only details (U96). It opens in the shared modal, and the item page is its plain fallback without JavaScript.
- The icon has a label such as "Details for Healing potion", is reachable by keyboard, and opening it does not trigger the row's other actions (for example selecting or buying).

**U96 GM-only item details.** As a game master or club admin, I want a private section on an item for secrets, such as a curse, so players only see what their characters know. *(items, agent_access)*
- An optional "GM-only details" text field on each catalogue item, edited on the item form.
- Only game masters and club admins see it: on the item page, in the item modal (U95), the edit form and the catalogue. Players never see it anywhere, including the modal, printed item cards and loot cards, shop and inventory pages, and responses to players.
- A game master's agent can read and propose the field like other item fields (A5). Everything else about an item is visible to players.

