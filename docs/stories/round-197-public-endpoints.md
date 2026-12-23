## Round 197: public endpoints (2026-12-23)

Endpoints that work without a sign-in refuse bad input and archived clubs.

**U1016 Public endpoints refuse bad input and archived clubs.** As a club admin, I want public endpoints to refuse bad input and archived clubs, so that outsiders cannot cause errors or read old data. *(mail, accounts, play_sessions)*
- A webhook call with a bad signature of any form gets 401.
- A signed webhook body that is not a JSON object gets 400.
- An error report never holds a part of a request value, even when the message is long.
- The calendar feed of an archived club answers 404, and works again with the same link after a restore.
