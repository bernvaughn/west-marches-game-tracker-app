## Round 39: shop rotations and shop dates, from club feedback (2026-12-05)

A game master at Vassalboro Public Library sent feedback through the site feedback form. Downtime actions (A16) and quests (A32) already take start and end dates and show on the agenda (U70). Shop rotations are the one part of the agenda that agents cannot propose at all. This round adds two stories. The first lets agents propose rotations themselves. The second lets agents give a proposed shop opening and closing dates. Everything agents propose still needs a club admin to approve it.

**A39 Agents propose rotations.** As a game master's agent, I want to propose, change or retire a shop rotation. So a club admin can approve when a group of shops opens and closes. *(agent_access, shops)*
- Add `propose_rotation`, `propose_rotation_update` and `propose_rotation_retire`. They work like the downtime action and quest ones (A16, A17, A32). A club admin approves them (A18). Nothing exists or changes until then.
- A rotation has a name, a start date (`start_date`), an optional end date (`end_date`), and one or more shops. None for the end date means it never closes. The field names match downtime actions, even though the model calls them `open_date` and `close_date`. Name a shop by `shop_id`, or by `shop_ref` for a shop in the same bundle (A20, A31).
- A bundle can hold rotations, so a seasonal set is one approval. A set can hold items, shops, stock, a downtime action, a quest, and the rotation that opens the shops. The rotation waits for its shops. Rejection creates nothing.
- Update changes the dates, the name, or the list of shops. The full new list replaces the old one. Retire sets an end date and never deletes a rotation.
- Rotation names are not unique (S2), so update and retire name a rotation by id. Agents read rotations first through a read tool (`list_rotations`, or rotations inside `get_shop`). It returns id, name, dates, shops and which shops are open today.
- Update and retire refuse with a clear reason if the rotation changed since the proposal (A17's stale check).
- `validate` (A24) covers the new kinds. It returns every problem at once and creates nothing. The usual limits apply: an idempotency key and the pending cap.
- Undo works as in A13 and A18. It removes a rotation the approval created, or puts back the old dates and shops. It is refused with a reason if the rotation was changed after approval.
- Approving one rotation of a bundle alone works with its rotation; the rotation waits for its shops. This changes A20 and A24.

Open questions:
- May a rotation have no shops? Suggest: at least one shop on create.
- May `propose_rotation_update` add or remove one shop without the whole list?
- May rotation dates be in the past? Suggest: yes, as the admin form allows them.

**A40 Shop dates as a shorthand.** As a game master's agent, I want `propose_shop` and bundle shops to take optional opening and closing dates. So approval creates the shop and a one-shop rotation named after the shop in one step. *(agent_access, shops)*
- `propose_shop` and shops in `propose_bundle` (A10, A20, A31) take optional `start_date` and `end_date`. The names and date rules match downtime actions (A16): ISO dates, end not before start, same day allowed.
- Approval creates the shop and a one-shop rotation named after the shop, in one transaction. The shop shows on the street and on the agenda (U70). Rejection creates nothing.
- Only `start_date`: open from that day with no close date. Both dates: open for that range, both days inclusive (as S2).
- An `end_date` with no `start_date`: refused with a clear reason that names the field.
- Neither date: no rotation is made, as today. The shop is created with no rotation. The `propose_shop` description says plainly that the shop will not show until a rotation holds it.
- The review page, the diff and the dry run show the rotation that will be made. It shows name, open date, close date (or "no close date").
- `validate` (A24) and the dry run check the dates and report every problem at once with the others.
- `describe_mcp` (A30) lists the new fields, the date rules and the no-date behaviour.
- Undo of the shop also removes the one-shop rotation it made, when nothing else uses it (as A13). Undo is still refused if the shop has stock, history, favourites, or was edited, as today.
- Do not add `rotation_name`. A season with several shops uses A39's rotation, which lists its shops.
- A shop proposal with dates plus a rotation that lists the same shop in one bundle is refused. This keeps a shop from getting two rotations by accident.
- Approving one shop of a bundle alone works with its rotation; the one-shop rotation waits for nothing. Audit log, idempotency key and pending cap are unchanged from A10.
- This changes A10 and A20.

Open questions:
- Neither date on `propose_shop`: keep "no rotation" (proposed), or add `always_open` to make a rotation from the approval date?

Out of scope:
- Changing the dates of an existing shop (no `propose_shop_update`).
- Rotations for player stalls (they have none).

