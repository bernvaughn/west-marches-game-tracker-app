## Round 230: Session dates show the club's day (2026-12-24)

A session headline names the day the session is on in the club's time zone, not the UTC day.

**U1129 Session dates show the club's day.** As a player, I want the date in a session headline to be the day the session is on, so that I turn up on the right day. *(play_sessions)*
- A club in New York with a session at 7 PM or 11:30 PM local shows that local day on the session page, the sessions page, the dashboard, club home and the RSVP page from an email.
- A club in Auckland with a 9 AM session shows that local day.
- A test fails if a template formats a session moment with the built-in date or time filter.
