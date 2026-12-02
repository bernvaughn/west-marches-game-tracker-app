## plan
- [x] Implementation plan created and accepted

## code
- [ ] Create shop_stock_update change kind with validate, snapshot, apply, undo, diff
- [ ] Register shop_stock_update in change_kinds/__init__.py
- [ ] Update get_shop MCP tool to include stock_id in stock rows
- [ ] Add propose_shop_stock MCP tool
- [ ] Write tests for change kind (apply, undo, diff, validate, snapshot)
- [ ] Write tests for MCP tools (propose_shop_stock, get_shop)
- [ ] Write tests for review views (list, detail, approve, reject, undo)
- [ ] Update README MCP section
- [ ] Update docs/USER_STORIES.md with new stories

## review
- [ ] An agent can propose adding, changing and removing stock lines for one shop. The shop is unchanged until approval.
- [ ] The review page shows a clear before and after table and warns about lines that changed since the proposal.
- [ ] Approve applies every line or none (one transaction). Undo restores the snapshot, and refuses with a clear reason for lines changed since.
- [ ] Tests cover each line action, each refusal, the stale warning, approve, reject and undo.
- [ ] Screenshots are taken in review, not in code (the review page at 1280 and 390 px).
- [ ] Open the PR.

## merge
- [ ] An agent can propose adding, changing and removing stock lines for one shop. The shop is unchanged until approval.
- [ ] The review page shows a clear before and after table and warns about lines that changed since the proposal.
- [ ] Approve applies every line or none (one transaction). Undo restores the snapshot, and refuses with a clear reason for lines changed since.
- [ ] Tests cover each line action, each refusal, the stale warning, approve, reject and undo.
- [ ] Screenshots are taken in review, not in code (the review page at 1280 and 390 px).
- [ ] Open the PR.

## verify
- [ ] An agent can propose adding, changing and removing stock lines for one shop. The shop is unchanged until approval.
- [ ] The review page shows a clear before and after table and warns about lines that changed since the proposal.
- [ ] Approve applies every line or none (one transaction). Undo restores the snapshot, and refuses with a clear reason for lines changed since.
- [ ] Tests cover each line action, each refusal, the stale warning, approve, reject and undo.
- [ ] Screenshots are taken in review, not in code (the review page at 1280 and 390 px).
- [ ] Open the PR.