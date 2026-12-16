## Round 7: new features (2026-11-12)

Ideas from the owner while round 6 was being built.

**U63 The app is called Downtime Market.** As a club admin, I want the app to have its own memorable name that says what it is for, D&D clubs whose players spend their loot between sessions, so it is easy to recommend and doesn't clash with names others already use. *(site-wide)*
- Everywhere the app names itself, it says "Downtime Market" instead of "West Marches": the browser tab title, the side menu's header (U59), the sign-in, signed-out and password pages, the design reference page, the MCP server's instructions and OAuth names (A1), the project description, and the README.
- "West Marches" stays where it means the style of campaign, not the app, for example "the West Marches XP table" (M13).
- The sign-in page has a one-line tagline under the name, for example "Spend your loot between sessions."
- The repository, folders and code names do not change.

**U64 Player shops.** As a player, I want my character to sell its junk from its own shop on the street, so other players can buy what I don't need while I'm away. *(player_characters, shops, ledger)*
- A player shop belongs to a character. On the character sheet, the owner, a game master or a club admin can switch "Sell my junk in my shop" on or off. It starts off.
- When it is on, the shop lists every item the character has marked as junk (U45), at the junk quantity.
- A character's shop shows on the street (U47) only while its switch is on and at least one item is listed.
- Another character buys an item at its base value (U8), and the whole price goes to the seller. The sale is instant: coins and the item move straight away, with no approval, and both characters' ledgers show it. The seller's junk mark drops by the quantity sold. The usual buy confirm (U31) and "can't afford" rules apply.
- A player can open their own characters' shops to see what is listed, but can't buy from them.
- Player shops have no rotations or open dates; they are open whenever they show on the street.

**U65 Player shops on the street.** As a player, I want player shops to look different from the club's shops and sit at the end of the street, so I can tell a player's stall from a real shopkeeper. *(shops)*
- Player shops come after all of the club's own shops on the street, ordered by character name. Filler then pads the row as usual (U52).
- A club admin sets three street settings for the club, each a whole number from 0 up:
  - **Minimum empty buildings between shops**, starting at 0: the fewest empty buildings between any two neighbouring shops, of any type.
  - **Maximum empty buildings between shops**, starting at 2: the most empty buildings between any two neighbouring shops, of any type, and before the first shop. This replaces the fixed two in U60. It can't be lower than the minimum; the form says so.
  - **Minimum empty buildings before player stalls**, starting at 1: the fewest empty buildings between the last club shop and the first player stall. Where this is higher than the maximum, it wins for that one gap.
- Between club shops, the empty buildings come from their street positions (U60), then are raised to the minimum or lowered to the maximum. Player stalls have no street positions, so neighbouring stalls get the minimum.
- Each player shop has its own look that is clearly not a club shop: for example a market stall with a striped awning, in one shared colour. The sign shows "<character name>'s stall".
- A player shop's page has no shopkeeper silhouette and no keeper name. Its banner shows the character's name and the stall look, then the table of listed items with Buy buttons, and the buyer's Your inventory card (U44) below.
- A player looking at their own character's shop sees "This is your shop", no Buy buttons, and a link to the character sheet to change what is listed.

