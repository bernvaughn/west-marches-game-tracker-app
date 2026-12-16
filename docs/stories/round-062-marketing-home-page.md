## Round 62: marketing home page (2026-12-15)

**U374 Visitors see a home page with the demo, the plans and log in.** As a visitor who is not signed in, I want a home page that offers the demo, the plans and log in, so I know what the site is and where to go. *(accounts)*
- An anonymous visitor at `/` sees a short pitch and three choices: "Try the demo", "See the plans" and "Log in".
- A signed-in person at `/` still sees "Your clubs". In demo mode the home page behaves as before.
- The demo link comes from the `DEMO_SITE_URL` setting. It defaults to `https://demo.downtimemarket.com`.
- Both responses send `Cache-Control: private, no-store` and `Vary: Cookie`.
- Acceptance: the page shows all three choices at 390px and 1280px wide.

