## Round PR2481: Character edit page keeps writing and keeps Save in view (2027-01-01)

**U248101 The character edit page keeps a draft of unsaved changes.** As a player on a phone, I want my typing kept if I leave the edit page, so that I do not lose work. *(player_characters)*

- The draft is kept on the device, one per member and character, and is offered when I return.
- A good save clears it. A draft that matches the saved values is not offered.
- A second person who signs in on the same device does not see the draft.

**U248102 Save stays in view on the character edit page.** As a player on a phone, I want Save to stay on screen while I scroll, so that I do not scroll to the bottom. *(player_characters)*

- Save and Cancel sit in the shared save bar, above the bottom bar.
- The bar does not cover the field in use or an error.

**U248103 The edit page shows Current only for a changed field.** As a player, I want to see the saved value only when I change a field, so that the page is shorter. *(player_characters)*

- With JavaScript, Current shows only once a field differs from its saved value.
- Without JavaScript, Current always shows.
- Nothing scrolls sideways at 375 px or 1280 px.
