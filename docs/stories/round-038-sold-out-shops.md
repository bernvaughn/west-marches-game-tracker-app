## Round 38: sold-out shops (2026-12-05)

Today, when a shop's limited stock reaches zero, players cannot see it. Sold-out rows just vanish in the shop, and when every item is gone the page says "Nothing in stock right now.", the same text a shop with no stock at all gets. On the street the shop building looks the same whatever its stock; the only street badges are "★ Recent" and "Closing soon" (S13). Only the admin shop edit form marks a row "(Sold out)".

The owner wants a visible out-of-stock indicator on the street, and in the shop view when a player clicks into it.

**U187 Show when a shop is sold out.** As a player, I want to see when a shop has sold out of everything, so I do not waste time walking into an empty shop. *(shops)*
- **Street ribbon.** A "Sold out" ribbon on the shop's sign, styled like the "Closing soon" ribbon (S13). It shows when the shop has at least one live limited-stock row and every live row is at 0. A shop with any unlimited row (quantity null), any quantity left, or no live rows at all does not show it. A partly sold-out shop looks normal. The ribbon can show together with "Closing soon". Player stalls (U64, U65) never show it.
- **Shop page.** Sold-out rows stay in the table, dimmed, with a "Sold out" badge in place of the quantity and the Buy button. When every live row is sold out, a banner at the top says "Everything here has been sold." A shop with no stock rows at all keeps "Nothing in stock right now."
- **Retired items.** Retired items stay hidden everywhere, as today. They do not count for the ribbon or the banner.
- **Accessibility.** The ribbon and badges use text, not only colour. Sold-out rows have no Buy button, so they cannot be bought by keyboard. Dimmed text still meets contrast. Each sold-out row has screen-reader text.
- **Open status and pickers.** Open status is decided only by rotations (`open_shops`, `is_open`), never by stock. A sold-out shop stays open on the street, in the shop switcher (S14), and in the sell and junk shop picker (U117). Selling never touches stock, so players can still sell to a sold-out shop.
- **Where to buy (U73).** A sold-out item is not offered: `_open_stock` excludes quantity 0. A test checks this rule stays. `get_healing_potion_stock` also uses `quantity__gt=0`.
- **Buying a stale row.** A stale page answers "Already sold: someone bought the last one." Buy modal is U31.
- **Restock.** No restock rule exists. Stock rises only by hand: an admin edits quantity on the shop form, a rotation "Copy stock" overwrites quantity with the source's, and an agent proposal needs admin approval (A31). So the banner does not promise a restock, because no rule restocks a shop.
- **Admin views.** Unchanged except that they match the same words ("Sold out").
- **Performance.** The street reads one stock query per page (no N+1).

### Open questions
- Add a restock rule (weekly refill, or per rotation) or a "restocks on <date>" note? Options: none (as now) / manual note per shop / automatic refill.
- Should a sold-out shop sort last on the street or stay in its position? Options: keep position (proposed) / move last.
- Should the "Recent" and favourite filters/tabs hide sold-out shops? Options: no (proposed) / add a filter.
- Should a "notify me when back in stock" exist? Likely out of scope.


