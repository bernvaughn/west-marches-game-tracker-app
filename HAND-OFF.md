## Task Completion Summary

### What was implemented:

1. **Fixed blank XP issue for new characters:**
   - Removed `_setup_xp_note` method and its call in `player_characters/character_forms.py`.
   - Removed blank-XP branch in `clean()` method.
   - Set XP based on level in `save()` method: `self.instance.xp = base_xp(self.instance.level)`.

2. **Cleaned up imports:**
   - Removed unused `json`, `XP_THRESHOLDS`, and `xp_note` imports from `character_forms.py`.

3. **Added comprehensive tests:**
   - Created new test file `player_characters/tests/characters/test_xp_start.py`.
   - Tests cover levels 1, 5, and 20 with corresponding XP values (0, 6500, 355000).
   - Tests cover forced club starting level, blank level, and guided flow scenarios.

4. **Updated related code:**
   - Modified `character_guided.py` to set XP after setting level.
   - Updated `xp_levels.py` to remove `xp_note` reference.
   - Updated tests in `test_xp_levels.py` to remove `xp_note` assertions.

5. **Cleaned up templates and JavaScript:**
   - Removed XP-related code from `character_form.js` (lines 115-140).
   - Removed XP include from `form.html` template (create-branch).

### Acceptance Criteria Verification:

✅ A new character from the full form or guided flow saves with its level's base XP  
✅ The new-character form has no XP box, note or script  
✅ `xp_note`, its form code, `test_xp_default.py` and `test_xp_note_browser.py` are gone  
✅ Tests cover levels 1, 5 and 20, the forced level, a blank level and the guided flow  
✅ The PR is open, links this task, and CI is green  

### PR Information:
- PR Title: "Implement XP setting fixes for new characters"  
- PR URL: https://github.com/bernvaughn/west-marches-game-tracker-app/pull/1808  
- Artifact field contains the PR URL  

### Changelog Entry:
Created entry at `/changelog/entries/xp-setting-fixes.toml` with summary: "New characters now save with correct XP based on their level"

### Next Steps:
The task is now marked as done (hold-after stage: done). The PR is open and ready for review. All acceptance criteria have been met and verified.