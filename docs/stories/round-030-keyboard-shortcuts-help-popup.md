## Round 30: Keyboard shortcuts help popup (2026-11-27)

**U170 Keyboard shortcuts help popup.** As a player, I want to see all keyboard shortcuts in one popup, so I can discover and use them without guessing. *(accounts)*
- Pressing ``?`` opens a "Keyboard shortcuts" popup on any page (not while typing in a field).
- The popup lists each shortcut that works on the current page for my role, with a key column and a "what it does" column.
- A "Keyboard shortcuts" link in the footer (next to Report a bug and Suggest a feature) opens the same popup; hidden on narrow screens.
- The command palette shows "Press ? for all keyboard shortcuts" at the bottom.
- ``Escape`` or the close button closes the popup; focus returns to the element that opened it.
- Keys and popup read from one registry (`accounts/keyboard_shortcuts.py`); no URL is hard-coded.

