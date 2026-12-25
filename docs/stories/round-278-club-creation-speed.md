## Round 278: Creating a club is fast (2026-12-24)

Creating one club ran about 4,700 database queries and took several seconds.

**U1390 A new club is created with at most half the queries.** As a site admin, I want a new club to be created quickly, so that the Create club page does not stall. *(accounts)*
- Creating one club with its seed data runs at most half the queries it ran before.
- A new club has the same seeded rows as before.
- Seeding a club a second time changes nothing.

**U1391 The Create club button says it is working.** As a site admin, I want the Create club button to say "Creating the club…" and stop taking clicks, so that I do not submit the form twice. *(accounts)*
- After a click, the button is disabled and shows "Creating the club…".
