## Round 210: A new club's first hour (2026-12-23)

A new club admin gets a chosen time zone, a First steps card, a welcome email and a list of players who have not confirmed their email.

**U1045 The club's time zone is chosen, not defaulted.** As a new club admin, I want to choose and confirm my club's time zone once, so that session times are right from the start. *(accounts)*
- A new club does not keep UTC by accident.
- The club home shows a notice until the admin has checked the time zone.
- The admin can dismiss the notice once.

**U1046 First steps for a new club.** As a new club admin, I want a short checklist on my home page, so that I know what to do first. *(accounts)*
- The card lists five steps: time zone and rules edition, invite players, look at the shop, schedule a session, add a downtime action.
- Each step ticks itself off from the club's data.
- The admin can dismiss the card.

**U1047 Welcome email with a sign-in link.** As a new club admin, I want a welcome email with a sign-in link, so that I do not need a temporary password passed on by hand. *(accounts)*
- The email names the club and links to sign in.
- The link works for 7 days.

**U1048 Show people who have not confirmed their email yet.** As a club admin, I want to see who has not confirmed their email, so that I can nudge them. *(accounts)*
- The Waiting tab on Invites lists unconfirmed emails.
- A confirmed person leaves the list.

**U1049 Plus-only links stay out of the Free plan menu.** As a club admin on the Free plan, I want the menu to hide Plus-only links, so that I do not click into a dead end. *(accounts)*
- A Free club does not see links to Plus-only pages.
- A Plus club sees them as before.

**U1050 Small first-hour fixes.** As a new club admin, I want small rough edges fixed in my first hour, so that setup feels clear. *(accounts)*
- Wording and links on the first pages are clearer.

**U1051 First steps data and the home notice dismiss button.** As a club admin, I want the first-steps data and a dismiss button for home notices, so that each notice goes away once I have dealt with it. *(accounts)*
- First steps done flags come from the club's data only.
- Only a club admin can dismiss a notice, and the first time stays.
- The dismiss button returns only to a page on the same site.
