## code
- [x] `starting_common.py` has template resolution, class and background lookup, line validation, entry snapshot/equality/restore, level band grouping, and a coin formatter
- [x] Tests for template resolution, line validation, band grouping and the coin formatter pass
- [x] The shared review template shows before and after lists, the not-active notice, the active-template-changed notice, and the future-claims-only line
- [x] Eight stub kinds register, each in its own module, and each refuses with "not built yet"
- [x] Five empty `tools_starting_*` modules are imported in `mcp/server.py`
- [x] `propose_starting_level_remove(table="coins"|"magic")` routes to the right kind and refuses any other table
- [x] `previews.py` and `summary.py` dispatch to `preview(change)` and `summary(change)` in each kind module
- [x] `MAX_STARTING_LINES = 50` and related limits are in `mcp/limits.py`, and shared test fixtures exist
- [x] No model change and no migration
- [x] `describe_mcp` and the existing tests still pass
- [x] The PR is open and links the task

## verify
- [ ] CI is green
- [x] The PR is merged