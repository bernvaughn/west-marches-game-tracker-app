## Database and feature notes

- **Trade/Transfer models removed from database.** The `Trade` and `TradeLine` models were dropped (player_characters migration 0010) and `LedgerEntry.Kind.TRADE`/`TRANSFER` were dropped (ledger migration 0004). `JunkMark` remains. Old ledger notes stay as text.
- **No trades or transfers between characters.** Players cannot give or send items or coins to another character, including their own. Otherwise a player could make many characters, feed everything to one, and sell it for unlimited coins. Game masters and club admins can still give and take items by manual adjustment (U14).
- **Stacked items (U123-U131).** One pool of whole units per character and item. Bundle size lives on the shop line, not on the item, so a shop can sell the same item in several bundle sizes, each with its own stock. Combining is automatic, and every action takes a unit count, so there is no split or combine feature. Sale prices come from the total units sold.
- **Player shops (U64/U65) remain unchanged** and continue to provide the safe player-to-player economy via fixed-price buying and selling.

