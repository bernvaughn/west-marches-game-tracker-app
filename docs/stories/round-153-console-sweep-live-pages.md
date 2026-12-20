## Round 153: Console sweep covers live pages (2026-12-20)

**U833 The console sweep loads every live page, and stale skip reasons fail CI.** As a maintainer, I want the sweep to visit pages once marked as stubs, so a CSP break on them shows up. *(scripts)*

- Twelve live pages (spell picks, play copies, table sheets, hit points, enchant, AC method and worn) are in the sweep.
- A skip reason that says "404" must match a real 404 answer to a GET.
