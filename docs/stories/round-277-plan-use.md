## Round 277: Plan use page (2026-12-24)

A club admin could not see how close the club was to its plan limits.

**U1510 I see each plan limit as used of limit.** As a club admin, I want a page that shows players, characters, items and town entries against the plan, so that I know when the club nears a limit. *(accounts)*
- Each row reads "used of limit" with a bar, or "No limit".
- A row at or over the limit says so in words.
- Under characters, a note says that characters of people who left count until I archive them.

**U1511 Only club admins and the owner open the page.** As a club owner, I want the numbers kept from players, so that plan details stay with the people who run the club. *(accounts)*
- A game master who is not an admin, and a player, get a refusal.
- The page cannot be changed by a POST.

**U1512 The page lists plan features and links to the plans.** As a club admin, I want to see which features are on and where to compare plans, so that I know what the plan gives. *(accounts)*
- Each feature shows On or Needs Plus.
- The page links to the plans page, and club settings links to the page.
