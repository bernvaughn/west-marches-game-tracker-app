## Round 263: History groups downtime results and has a filter (2026-12-25)

A player's History page held 82 to 87 rows, most of them downtime results. It had no filter.

**U1315 A run of one downtime action shows as one row.** As a player, I want a run of results of the same action folded into one row with a count and a total, so that the page is short. *(ledger)*
- "Odd Jobs Around Town x6: 84 gp". A different action, a reversal or any other entry ends the run.
- A result on its own stays a plain row.

**U1316 The row opens to show each result.** As a player, I want to open the folded row, so that I can see every result. *(ledger)*
- Each member shows its date, its number, its note and its lines.

**U1317 The History page has a filter.** As a player, I want All, Coins, Items, Downtime and Sessions, so that I find a kind of row fast. *(ledger)*
- An unknown value shows all rows.

**U1318 The pager keeps the filter.** As a player, I want page 2 to stay filtered, so that I do not lose my place. *(ledger)*
- A new filter starts at page 1.

**U1319 The page runs a fixed number of queries.** As a player, I want the page to load fast with many results, so that a long history does not slow it. *(ledger)*
- The query count does not grow with the number of downtime results.
