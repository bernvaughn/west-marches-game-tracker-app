## Round 55: public demo (2026-12-14)

Stories U340 to U347 are built.

**U340 Try the demo.** As a curious visitor, I want to open the demo site and press one button to try the app without an invite, so I need no sign-up and no email. *(sandbox)*
- The demo runs as a second instance with `DJANGO_DEMO_MODE=1`. With it unset, the live site works as before and the `/demo/` pages answer 404.
- The demo has its own database, cookie names and host-only cookies.
- One press of the button creates a visitor and a player membership. The visitor cannot see another sandbox.
- The visitor can end the demo, which deletes the sandbox.

**U341 Demo is full, and one IP.** As the site owner, I want at most 10 demo sandboxes to exist and one IP address to claim only a few, so the demo cannot grow without limit. *(sandbox)*
- Each sandbox has a slot from 1 to 10. A slot is unique, and the database refuses slot 0, slot 11 or a repeated slot.
- When all slots are taken, a new visitor sees a plain "demo is full" answer with status 503.
- One IP address may claim 3 sandboxes in 24 hours. Past that the visitor sees status 429.

**U342 Sandbox expiry and deletion.** As the site owner, I want a sandbox to expire after 1 hour idle or 24 hours of age, so old demo data is deleted. *(sandbox)*
- A spare sandbox never expires.
- A claimed sandbox expires at the earlier of 1 hour after last use and 24 hours after the claim.

**U343 Ready club and one character.** As a visitor, I want a sandbox club to be ready when I press the button, and one character to play, so I land in the demo club at once. *(sandbox)*
- A timer keeps 2 spare sandbox clubs prepared, seeded with a demo club, items, shops and quests.
- A claim takes a spare and does no seeding.
- A visitor makes one character. A second try goes back to the first one. The character starts with 3 downtime points.

**U344 Demo lockdown.** As the site owner, I want risky pages to be closed on the demo, so visitors only reach the shop, character, quest and downtime pages. *(sandbox)*
- Print, export, feed, calendar, agent, OAuth, admin, feedback, newsletter, password and token pages answer 404.
- The demo sends `X-Robots-Tag: noindex` and a robots file that disallows all.

**U345 No email in the demo.** As the site owner, I want the demo to send no email, so the demo cannot be used to spam anyone. *(sandbox)*
- In demo mode the mail backend is the disabled backend and mail is switched off.
- No page of the demo asks for an email address or sends a message.

**U346 Demo request limits.** As the site owner, I want limits on requests and storage on the demo, so one visitor cannot overload the server. *(sandbox)*
- A visitor gets status 429 above 60 requests or 15 posts a minute, and a sandbox allows 300 writes.
- A body over 32768 bytes gets status 413. The daily transfer and the database size have a cap.

**U347 Demo install notes.** As the site owner, I want install notes for the demo instance, so I can run it as a second service. *(sandbox)*
- `docs/DEPLOY.md` describes the second service, its database, secret key and limits.

