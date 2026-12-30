## Round PR 2406: guard against plain foreign key selects in the admin

**U2406 New admins keep fast foreign key widgets.** As a site admin, I want a test to fail when an admin form shows a plain foreign key dropdown, so new admins stay fast. *(core)*
- The test fails on a plain foreign key select in any editable first-party admin or inline.
- Two fields stay as selects, each with a reason: item leaves-behind and favorite shop content type.
- A misspelled or fixed entry in the allowlist fails the test.
