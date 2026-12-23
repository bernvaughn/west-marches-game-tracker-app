## Round 196: error reports (2026-12-23)

A server error files a short bug report for the site admins, with no secrets in it.

**U1015 A server error files a bug report.** As a site admin, I want each server error to file one bug report, so that I hear about errors without asking players. *(accounts)*
- An unhandled 500 files one bug report with the class, message, place, method, path, club and version.
- The report holds no form data, query string, cookie, token or user.
- The same error adds to a count. A closed report with a new version files a new report that links the old.
- The site files at most 20 new error reports an hour. No email goes out.
- A failed write is logged, and the player sees the normal error page.
