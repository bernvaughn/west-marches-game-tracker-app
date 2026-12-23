## Round 195: reasons to come back (2026-12-23)

Players get a few quiet reasons to return between sessions, and GMs see who has gone quiet.

**U1005 The site remembers my last visit before today.** As a player, I want the site to remember my last visit before today, so that New badges stay the same all day. *(accounts)*
- The membership keeps the latest visit and the last visit before today.
- The visit before today stays the same for the whole club-local day.
- A member with no earlier visit has no New badges and no card.
- The site still writes the visit at most once an hour.

**U1006 One rule decides New and Ending.** As a player, I want one rule to decide what is New and what is Ending, so that every page agrees. *(core, downtime, quests)*
- A downtime action or quest opens on its start date, or on the day it was created.
- A thing is New when it opened after the club-local date of the last visit before today.
- Ending shows from 6 days before the end day to the end day. Ending wins over New.
- Only live, visible things count: feature on, live today, not held by a goal, quest not full.
- A shop opens and ends by its open rotations. A rotation with no close date does not end.

**U1007 See New and Ending badges in the Town.** As a player, I want to see New and Ending badges in the Town, so that I know what to look at. *(shops)*
- Each lot shows one badge: "New", "Ends today", "Ends tomorrow" or "Ends in N days".
- The badge has visible text and a hidden "Status:" prefix for screen readers.
- The badge reads well in light and dark mode.
- The Town runs at most one extra query.

**U1008 See New and Ending badges on the Downtime page and the Quest board.** As a player, I want to see New and Ending badges on the Downtime page and the Quest board, so that I can spot new work and work that ends soon. *(downtime, quests)*
- Each action and quest row shows the same badge as the Town.
- Upcoming, ended and held rows show no badge.
- The rows already carry their dates, so the pages run no extra query.

**U1009 See New and Ending badges on the dashboard.** As a player, I want to see New and Ending badges on the dashboard, so that I see them where I start. *(accounts)*
- Quests and downtime in the ready list show the same badge.
- Only one badge shows on a row, and Ending wins.
- The ready list runs no extra query.

**U1010 See what happened since I was last here.** As a player, I want a card that says what happened since I was last here, so that I can catch up after a long break. *(accounts)*
- The card shows when my last visit before today is 3 or more days ago.
- It lists downtime points earned, items received and coins received.
- It lists up to 5 things that opened, then "and N more" with a Town link.
- Each line links to its page. The card has no dismiss button and goes away tomorrow.

**U1011 Set when the what's-new email goes out.** As a GM, I want to set how many days after a session the what's-new email goes out, so that I control how often players get mail. *(mail)*
- The reminder settings page has a "What's new email" field under the reminder days.
- The value is whole days from 1 to 21. Empty means off, and off is the default.
- Players can turn off "What's new emails" on the preferences page.

**U1012 Get one what's-new email after a session.** As a player, I want one what's-new email after a session, so that I hear about new and ending things. *(mail)*
- The email goes out from 09:00 club-local on the session day plus the set days.
- It lists things that opened since my last visit and things that end within 7 days.
- Each list shows at most 5 lines and "and N more". One button opens the Town.
- A member with both lists empty gets no email. Each session sends at most one email to a member.
- It skips members who turned it off and suppressed addresses. It includes a one-click unsubscribe.

**U1013 Suggest new and ending downtime in the newsletter.** As a GM, I want the newsletter to suggest new and ending downtime, so that I can tell players without extra work. *(newsletter)*
- "New downtime actions" lists actions that start after the previous session day.
- "Ending soon" lists downtime actions and quests that end before the next session.
- Each line has a key, so I can drop it as I do today.
- Each group follows its feature setting.

**U1014 See who has gone quiet.** As a GM, I want to see each member's last visit and unspent points, so that I can find players who have gone quiet. *(accounts)*
- The members page has "Last visit" and "Unspent points" columns, and both sort.
- Last visit shows the club-local date, or "Never".
- Only GMs and club admins see the columns.
- For anyone else, these sort keys fall back to name.
