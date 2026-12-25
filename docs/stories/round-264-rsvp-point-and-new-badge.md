## Round 264: The RSVP point shows at once; New waits for a settled club (2026-12-25)

An RSVP paid a point but the toast did not say so and the header tile stayed old. In a new club every member showed "New".

**U1320 The RSVP toast names the point.** As a player, I want to be told when my RSVP paid a point, so that I see the reward. *(play_sessions)*
- When my own answer pays, the toast says "You got 1 downtime point."
- A payout held while downtime is off does not count.

**U1321 An RSVP that pays nothing keeps the old toast.** As a player, I want the same message as before when no point is paid, so that it never claims a point I did not get. *(play_sessions)*
- A repeat answer shows "Your RSVP has been saved."
- A GM answering for another member shows the old text.

**U1322 The header points tile updates with no reload.** As a player, I want my downtime balance to change when I answer an RSVP, so that I see the new total. *(accounts)*
- `rsvpChanged` refreshes the header stats row.
- The stats row has its own refresh URL.

**U1323 New hides while most members are new.** As a club member, I want "New" to show only when it tells me something, so that a new club does not label everyone. *(accounts)*
- No member shows New while more than half of active members would be New.
- Deactivated members do not count.
- Otherwise the old rule applies.
