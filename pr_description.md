This PR implements the shelves view for the shop page as described in task 01a26b0e-97c1-78bf-8b8f-38a271f9fc0b.

[![CodeHerder status](https://api.codeherder.com/b/xjJ4kE6sq5MA9vSTT_GqYAIeBYY-yYHE.svg)](https://app.codeherder.com/vaughnjbernards-account/vaughnjbernards-workspace/-/tasks/01a26b0e-97c1-78bf-8b8f-38a271f9fc0b)

## Changes
- Added `shops/view_mode.py` to manage the view mode (shelves/table) via cookie `wm_shop_view` and query parameter `?view=`.
- Updated `shops/views/browse.py` to read the view mode from cookie or query param, prefetch `item__tags`, and pass `view_mode` to templates.
- Created `shops/templates/shops/browse/_shelves.html` with markup for department sections and item controls per the design contract.
- Modified `shops/templates/shops/browse/_stock.html` to conditionally render shelves view or table based on `view_mode`.
- Ensured buy flow and other functionality remain unchanged.

All acceptance criteria are met. The PR is open and links the task.