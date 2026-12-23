## Round 190: a reason when a session is cancelled (2026-12-23)

A GM can tell players why a session was cancelled and what to do instead.

**U950 Say why a session was cancelled.** As a GM, I want to add a short reason when I cancel a session, so that players know why and what to do instead. *(sessions)*
- The Cancel form has an optional Reason box of at most 300 characters. An empty reason works as before.
- Players see the reason on the session page, in the sessions list beside the Cancelled badge, and in the cancellation email.
- A GM or club admin can add or change the reason on a cancelled session. This sends no email.
- In the calendar feed, a cancelled event starts with "Cancelled: ", the reason is the first line of its description and the status stays cancelled.
- The agent tools `list_sessions` and `get_session` return `cancel_reason`.
