## Round 300: American spelling (2026-12-25)

British spellings stood in labels, help text, emails and the changelog. A check now keeps them out.

**U1531 The site uses American spelling in all text people see.** As the club owner, I want every label, message and email to use American spelling, so that the site reads the same way throughout. *(core)*
- No template, form label, message string or changelog summary holds a listed British spelling.
- A test fails when a new one appears. It skips code names, comments and tests.
- `AGENTS.md` holds the rule.
