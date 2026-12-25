## Round 256: The Economy page gives advice (2026-12-24)

The Economy page tells a GM when downtime out-pays the table or coins are not spent.

**U1280 Session income shows as its own source on the Economy page.** As a GM, I want awards from a session wrap-up or a session reward grant in a "Sessions" source, so that I can compare them with downtime. *(ledger)*
- A wrap-up award or a grant with a session counts as "Sessions".
- A grant with no session stays in "Awards".
- A reversal of a session award nets out in "Sessions".

**U1281 The Economy page says when downtime pays players over twice what sessions pay.** As a GM, I want a line with gp per player for each, so that I can see that downtime is too rich. *(ledger)*
- The line shows when downtime is over twice sessions in the last four full weeks.
- Players are the characters with a ledger entry in those weeks.
- The line links to the downtime actions.

**U1282 The Economy page says when players spend under a quarter of the coins they earn.** As a GM, I want a line with the percent spent, so that I can give coins a use. *(ledger)*
- The line shows when coins spent are under 25% of coins earned.
- The line links to shops and downtime actions.

**U1283 No advice shows with under two weeks of data.** As a GM, I want no advice from thin data, so that I am not misled. *(ledger)*
- Fewer than two full weeks with coins moved shows no line.
- The current partial week never counts.
