## Round PR2336: Wrap-up on a phone (2026-12-28)

**U2336 Wrap up a session on a phone without scrolling past empty boxes.** As a GM, I want each character's extras folded to one line, so a table of six fits on a few screens. *(play_sessions)*
- Each character who played is a fold with the name and a short summary, such as "no extras" or "+2 gp, 1 item".
- The Played tick sits on that line and works with the fold closed. "Mark as dead" is inside the fold.
- A fold opens only when it holds a value, a ticked reward request for that character, or an error.
- A closed fold still saves its values.
- Each character shows one blank item row and an "Add another item" button.
- The saved result adds up repeated items, for example "3 × Torch, 1 × Wolf pelt".
- At 375 px, six characters with no extras make a page under 3,000 px tall.
