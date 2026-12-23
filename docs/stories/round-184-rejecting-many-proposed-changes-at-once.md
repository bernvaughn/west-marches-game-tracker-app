## Round 184: reject many proposed changes at once (2026-12-23)

A club admin can reject ticked proposals in one request. This answers the "Bulk reject" open question of A38 with option (b): one shared reason.

**A122 Reject many proposed changes at once.** As a club admin, I want to reject several pending proposals in one step with one shared reason, so that I do not reject them one at a time. *(agent_access)*
- A club admin can send many proposal ids with one optional reason. Each pending, top-level proposal is rejected with that reason and one audit entry.
- A bundle's pending children are rejected with it.
- A proposal that is already decided, a bundle child, an id of another club or a bad id is refused with a reason. The others still go through.
- More than 50 distinct ids reject nothing and show an error.
- Only a club admin can do this. A game master or player gets 403 and an anonymous user goes to login.
- The list page then shows how many were rejected and each refusal with its reason.
