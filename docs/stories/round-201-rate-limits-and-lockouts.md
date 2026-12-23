## Round 201: rate limits and lockouts (2026-12-23)

Rate limits hold for IPv6 senders, and sign-in lockout counters survive a full shared cache.

**U1021 Rate limits count a sender once and keep lockouts safe.** As a site admin, I want one sender to count once however many addresses it uses, and lockout counters to survive a cache clean-up, so that guessing a password stays blocked. *(accounts)*
- An IPv6 /64 network counts as one sender in every limit keyed on an address.
- An IPv4-mapped IPv6 address counts as its IPv4 address.
- Two different IPv4 addresses still count apart.
- The sign-in account, device and two-factor counters have their own cache.
- A full shared cache does not delete a sign-in lockout.
