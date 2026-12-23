## Round 197: security fixes (2026-12-23)

Small fixes that close gaps found in a security review.

**U1016 An account with an unconfirmed email cannot become a club owner.** As a club owner, I want a club to refuse an account whose email is not confirmed, so that a sign-up with another person's email cannot take a club. *(accounts)*
- A site admin who creates a club for an unconfirmed admin or owner email sees a "not confirmed yet" message, and no club is created.
- An owner who offers the club to an unconfirmed account gets the same message, and no offer is stored.
- An unconfirmed account cannot accept an ownership offer that already exists.
- A confirmed account still gets a club or an offer as before.
