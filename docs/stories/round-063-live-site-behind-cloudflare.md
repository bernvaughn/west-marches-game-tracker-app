## Round 63: live site behind Cloudflare (2026-12-14)

**U348 Live site behind Cloudflare.** As the site owner, I want app.downtimemarket.com behind the Cloudflare proxy, so floods and bots stop before the server. *(deploy)*
- Caddy refuses peers outside Cloudflare's ranges and passes CF-Connecting-IP, so per-IP limits still work.
- Versioned static files are cached for a year, and HTML is not cached.
- `docs/DEPLOY.md` gives the owner's steps, checks and rollback.

