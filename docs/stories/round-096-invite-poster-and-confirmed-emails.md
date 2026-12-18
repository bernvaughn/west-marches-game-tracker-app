## Round 96: invite poster and confirmed emails (2026-12-18)

A club hangs an invite poster in a store or at a convention. A new account confirms its email before the club admins see the request, and an approved person gets an email with a link to the club. A person who waits can try the demo. Everything stays club scoped.

**U585 A new account confirms its email before club admins see the request.** As a club admin, I want a new account to confirm its email before I see its request, so that fake or mistyped addresses do not fill the Waiting to join list. *(accounts, mail)*
- Only an account made on the invite sign-up page must confirm. An existing account skips the step.
- The confirm link works for 24 hours and works once. A used or old link shows "This link no longer works".
- "Send it again" is limited to 3 sends per account per hour. Confirming does not sign the person in.
- An unconfirmed person can sign in and sees "Check your email". If the email cannot be queued, the page says so.

**U586 An approved person gets an email with a link to the club.** As a person who asked to join, I want an email when a club admin approves me, so that I do not have to check back by hand. *(accounts, mail)*
- The subject is "You joined {club}". The body has one sentence and the club link.
- A declined person gets no email and no reason.
- The email is never feature-gated. The demo still sends nothing.

**U587 A club admin prints an invite poster with club numbers.** As a club admin, I want to print a poster for a live invite link, so that people can scan it and ask to join. *(accounts)*
- The poster shows the club name, a large QR code, the link as text, "Scan to ask to join" and "Numbers as of {date}" in the club time zone.
- I switch each number on or off: players, characters, dead characters and items by default; sessions played, quests completed, shops in town and highest character level as extras.
- The poster is for club admins only and only for a live link.

**U588 A person who waits to join can try the demo.** As a person who waits to join a club, I want to try the demo, so that I can see the app while I wait. *(accounts, sandbox)*
- The demo button shows in the "Check your email" and the waiting states, and only when the demo has room.
- It opens the demo in a new tab. Text says the demo is a separate practice site and nothing there moves to the club.
- The demo banner adds "The demo is not part of any club."
- The main site caches the demo answer for 60 seconds. A failed read hides the button.

**U589 An account that never confirms its email is deleted after 7 days.** As a club admin, I want unconfirmed accounts to go away, so that the database holds no dead sign-ups. *(accounts, mail)*
- A daily job deletes an unconfirmed account after 7 days.
- It skips any account with a membership and any staff account.
- The join requests of a deleted account go with it.
