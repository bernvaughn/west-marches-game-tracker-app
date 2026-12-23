## Round 199: limits on email to every member (2026-12-23)

Two actions email every member of a club. Each now has a daily limit.

**U1018 Emails to every member have a daily limit.** As a club admin or game master, I want the site to stop mailing every member after a few sends a day, so that nobody can flood members with email. *(play_sessions, mail)*
- A club can send 3 calendar reset emails a day. The 4th reset still resets the link, sends no email, and says so.
- A session can send 3 start time change emails a day. The 4th change saves the new time, sends no email, and warns the game master.
- Another session or club has its own count.
- The counts start again the next day. Both limits are settings.
