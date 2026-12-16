## Round 37: changing proposals after they are sent (2026-12-05)

A29 lets an agent change a pending proposal, and `update_pending_proposal` does it. It refuses two cases: a bundle (A20), and a proposal an admin has already edited. Agents now send whole sets as bundles, so the first refusal hits often. These two stories remove both refusals. Nothing is decided until a club admin approves, so an agent changing a pending proposal never changes the site.

Owner decision (2026-12-05): when an agent updates a proposal an admin has edited, all of the admin's edits are replaced. They are shown, not kept (A37).

**A36 Change a pending bundle.** As a game master's agent, I want to change a bundle that is still pending, so I can fix one item or the shop's stock without sending the whole set again. *(agent_access)*
- `update_pending_proposal` accepts a bundle's id. It takes the bundle's full new content, in the same shape as when the bundle was proposed (A20, A31, A32). It replaces the content, not a patch, as A29 does for other proposals.
- The whole bundle is checked as `validate` (A24) checks it, including temp ids and refs. If any problem is found, nothing changes and every problem is returned at once.
- Children are matched by their temp id. A child with a known temp id is updated in place and keeps its place in the queue. A new temp id adds a child. A child left out is dropped from the bundle, and the result lists what was added, changed and dropped.
- A child that is already approved on its own (A20 lets an admin approve one item alone), or rejected, cannot be changed or dropped. The call is refused with the child and its status named, and nothing changes.
- The bundle's revision goes up by one, once, and it records when it changed (A29). Retrying with identical content changes nothing and bumps nothing.
- A child's own id still refuses with "part of bundle N; change the bundle", so the bundle is the one place to edit.
- The review page shows the bundle's current content, and that it was changed, and when.
- The pending cap is not used up, since it is the same bundle. The note limit applies.

**A37 Change a proposal after an admin edited it.** As a game master's agent, I want to change my pending proposal even if an admin has edited it, so a good proposal does not die because someone fixed a typo. *(agent_access)*
- `update_pending_proposal` no longer refuses with "An admin has already edited this proposal". It applies to single proposals and, with A36, to bundles and their children.
- The agent's new content replaces the proposal. The admin's saved edits are set aside, not applied. The proposal then shows the agent's version as the one to approve.
- The review page keeps the set-aside edits visible, marked "Your earlier edits, replaced when the agent updated it", so the admin can see what they changed. They can apply an edit again by editing the proposal again.
- The result tells the agent that an admin's edits were replaced, and which fields the admin had changed, so the agent can use the admin's values if it wants. `get_proposed_change` shows the admin's edited values to the agent, so it can read them before it updates.
- The admin is told: the proposal shows a notice "Updated by the agent after your edits", and the proposed changes list marks it, so it is not approved by mistake while expecting the old edits.
- Only the connection that made the proposal can change it, and only while it is pending (A29). A proposal that is approved, rejected or undone cannot be changed.
- The audit log records the update and that admin edits were replaced.

