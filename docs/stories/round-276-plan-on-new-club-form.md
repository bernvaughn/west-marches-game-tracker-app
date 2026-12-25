## Round 276: The site admin picks the plan on the new club form (2026-12-24)

The plan belongs to the owner's account. The site admin had to set it in Accounts before or after making a club.

**U1380 The new club form has a Plan choice.** As a site admin, I want to pick the plan when I create a club, so that I do not visit Accounts first. *(accounts)*
- The form has a Plan select that defaults to Free.
- Help text says the plan belongs to the owner's account and covers all of their clubs.

**U1381 An existing owner's plan starts in the field and can change.** As a site admin, I want the field to start at the owner's plan, so that I do not change it by accident. *(accounts)*
- A changed choice shows a notice first, then changes the owner's plan on the next submit.
- The pending starter pieces of the owner's other clubs are seeded when the plan changes.

**U1382 The plan is set before starter content.** As a site admin, I want a Plus club to have its Plus starter content at once, so that nothing waits as pending. *(accounts)*
- A club made with Plus has no pending starter pieces.

**U1383 Club created and the room refusal link to Accounts.** As a site admin, I want to see the plan and reach Accounts, so that I can change it. *(accounts)*
- "Club created" names the plan and links to Accounts.
- The club-room refusal links to Accounts for that owner.
