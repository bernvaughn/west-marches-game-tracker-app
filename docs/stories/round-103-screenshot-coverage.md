## Round 103: screenshot coverage for newer pages (2026-12-18)

The screenshot tool, the console sweep and the coverage guard read the page list in `scripts/screenshot_pages.py`. The list had fallen behind and missed the pages added in rounds 92-97.

**U635 The screenshot tools visit the newer pages.** As a reviewer, I want the audit and sweep to cover the invite, join, goals, starting gear, wrap-up, parcel, item sheet and search pages, so that layout regressions there are caught. *(scripts)*
- The page list names each new page with the role that can reach it and the fixtures that put it in a reachable state.
- A guard test fails when a GET page is in neither the page list nor the exclusion list with a reason.
- Removing one of the new pages from the list makes the guard test fail.
