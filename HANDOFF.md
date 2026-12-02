# Hand-off: Plan stage complete

## What was done
- Read the task specification and explored the codebase
- Understood the existing `shop_create` change kind, MCP tools (`list_shops`, `get_shop`, `propose_shop`), review views, and approvals system
- Created implementation plan (`IMPLEMENTATION_PLAN.md`)
- Set acceptance criteria with proof stages

## Key decisions
1. **New change kind**: `shop_stock_update` in `agent_access/change_kinds/shop_stock_update.py`
2. **Line actions**: `add` (item_id, bundle_units, quantity, sell_percent, buy_percent), `change` (stock_id, quantity, bundle_units, sell_percent, buy_percent), `remove` (stock_id)
3. **Validation**: Reuse `StockAddForm`/`StockEditForm` logic; refuse unknown/retired items, duplicates, missing lines; limit 50 lines
4. **Snapshot**: Store current values of all affected stock lines keyed by stock_id
5. **Stale check**: At approve time, compare snapshot with current DB; at undo time, compare applied with current DB
5. **Transaction**: All line changes in one atomic transaction
6. **get_shop update**: Add `stock_id` (ShopStock.pk) to each stock row

## Next steps for code stage
1. Create `agent_access/change_kinds/shop_stock_update.py` with validate, snapshot, apply, undo, diff
2. Register in `agent_access/change_kinds/__init__.py`
3. Update `get_shop` in `agent_access/mcp/tools_shops.py` to include `stock_id`
4. Add `propose_shop_stock` MCP tool in same file
5. Write tests in:
   - `agent_access/tests/test_changes_shop_stock_apply.py`
   - `agent_access/tests/test_changes_mcp.py` (extend)
   - `agent_access/tests/test_changes_views.py` (extend)
6. Update `README.md` MCP section
7. Update `docs/USER_STORIES.md` with stories A15-A18

## Files to reference
- `agent_access/change_kinds/shop_create.py` - pattern to follow
- `agent_access/mcp/tools_shops.py` - existing MCP tools
- `agent_access/services/changes.py` - propose/approve/undo services
- `shops/forms/manage.py` - StockAddForm/StockEditForm validation logic
- `shops/models.py` - ShopStock model