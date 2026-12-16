## Round 53: session defaults (2026-12-14)

**U320 A default location for new sessions.** As a club admin, I want to set a default session location, so nobody types the same place for every new session. *(sessions)*
- Session settings has an optional "Default session location" field, up to 200 characters.
- The new session form starts with it filled in. It can be changed or cleared before saving.
- Editing a session never changes its location. Changing the setting does not change existing sessions.
- Any other way of creating a session uses the default when it gives no location. With no default set, nothing changes.

