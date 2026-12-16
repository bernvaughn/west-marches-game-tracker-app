## Round 40: approving many proposed changes at once (2026-12-05)

A club game master's agent sent about a dozen "Update item" proposals that only change an icon (the item symbol). Each one takes a visit to its own page to approve (A18). The list shows only the kind, the name, the status, who proposed it and when, so the admin also cannot tell what a proposal changes without opening it. This story lets an admin approve many at once, and shows enough of each change to trust that.

**A38 Approve many proposed changes at once.** As a club admin, I want to tick several pending proposals and approve them together, and to see what each update changes in the list, so a long queue of small, safe changes does not take one page visit each. *(agent_access)*
- Select. On the Pending tab, each row has a tick box. There are "Select all" and "Clear" controls, in the same style as the bulk award page (D5) and the inbox (`data-wm-check-all`). They only touch the rows on screen. They are hidden if scripts are off, as on those pages.
- Approve selected. An "Approve selected" button opens a confirm modal. The modal says how many will be approved and lists them by kind and name. It has no fields to edit. To edit a proposal, the admin opens its page (A23).
- Same rules as one approval. Each proposal is approved in its own step, with the same checks as a single approval (A18): the stale check, validation, club admin only (a game master or player gets 403), and the audit log entry. One refusal does not stop the others, and a refused proposal stays pending.
- After. The page says how many were approved. It lists each refusal with the proposal's kind and name and the reason, as the single page would have shown it. Each approved proposal in the result links to its own page.
- Which ones. Only pending, top-level proposals can be ticked. A bundle (A20) is ticked as a whole and approves as one, as it does now. Its children are not in the list. A proposal the admin has edited is approved with the edits, as now (A23). A proposal the agent changed after an edit (A37) is approved as it shows now.
- The selection is only what is on screen. With a "Kind" filter on, "Select all" ticks only the shown rows, and the modal lists only ticked rows. A tick never hides inside a filter: changing the filter clears the ticks. The server also refuses an id that is not pending, not top-level or not in this club. It treats that as a refusal for that proposal, not as an error for the request.
- Limit. At most 50 proposals per bulk approval, so one request stays short. With more than 50 ticked, "Approve selected" is off and a line says "Tick at most 50 at a time." The server refuses a request above 50 and approves none of it. It does not approve the first 50. The admin approves in rounds of 50.
- See what changes. For an update, the Summary column shows the name, then what changes, for example `Bag of Tricks (Gray): symbol → 🪄`. It shows up to three fields, then "+2 more". Each field is the form's label with the new value, cut to about 40 characters. A rename shows as `name → New name`. The full change (every field, before and after) is on the review page only, which each row already links to (A11, A18). There is no hover text, so it works by keyboard and on a phone.
- Undo does not change. Each approved change can still be undone on its own page, with the same refusals (A13, A18). Bulk approval has no "undo all".
- The audit log records each approval as its own entry, the same as a single approval. It does not record that it was part of a bulk approval.
- The agent sees each outcome as before (A28). Bulk approval is not visible to it.
- Not in this story: bulk reject. See Open questions.

Open questions:
- **Bulk reject.** Should there be a "Reject selected"? Options: (a) not now, reject one at a time; (b) add "Reject selected" with one shared reason, which every agent then reads (A28); (c) add it with a reason box for each row. The owner asked for approve only.
- **The 50 limit.** Is 50 right? Options: 25, 50, 100, or no limit with a progress page. And above the limit: refuse the whole request (this story's choice) or approve the first 50 and report the rest as skipped.
- **The modal list.** Should the modal list every ticked row (this story's choice, so the admin sees each one) or only a count by kind, such as "12 Update item, 2 New shop"? A long list is safer but may need scrolling at 50 rows.
- **Summary for other kinds.** Should the Summary column show what changes for every kind (a new item's value, a shop's stock lines, a quest's dates) or only for updates (this story's choice)? Showing it for creates makes rows long. Retire proposals show as "retire" plus the name today.
- **Hover.** Should a row also show the full change on hover, in addition to the review page? This story says no.
- **Result links.** Should the result link to each approved change (this story's choice), or only list names?

