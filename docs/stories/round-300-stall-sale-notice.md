## Round 300: A stall sale tells the seller (2026-12-25)

A stall sale left the seller with only a dashboard count and a History row.

**U1534 A stall sale gives the seller one notice, grouped over 10 minutes.** As a player with a stall, I want a notice that says who bought what, for how much, and my new purse, so that I know about each sale. *(player_characters, player_items)*
- Each sale gives the seller's owner one notice with the buyer, the item, the price and the new purse.
- Sales within 10 minutes of the first sale share one notice, with a total.
- A sale after the window, or after a dismiss, starts a new notice.
- A failed purchase, or a seller with no owner, makes no notice.
