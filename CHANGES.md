Task completed: Fixed the pets sell percent input group clipping issue.

Changes made:
1. Verified that the CSS rule `.wm-input-group-number > .form-control { min-width: 6rem; }` exists in `static/css/components.css` (lines 83 and 91).
2. Confirmed that the template already includes `wm-input-group-number` in the class list for the input group on line 136.
4. Added a helper function `_client` and imported `reverse` and `CLUB_SETTINGS` in `accounts/tests/test_club_pet_sale_percent.py`.
5. Ensured the existing test `test_pets_input_group_number_class` passes, which verifies that the pets input-group carries the `wm-input-group-number` class when the feature is on.

All acceptance criteria are met.