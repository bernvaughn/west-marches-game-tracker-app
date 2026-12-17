## Shops: stories from your answers

**S1 Shop pricing.** As a club admin, I want each item to have a value, and each shop to have a default sell percentage (what players pay) and a separate default buy percentage (what the shop pays players) of that value, which I can override item by item within a shop, so that a shop can sell most items at 100% of their value but sell rope at 50%. *(shops, items)*
- Players can sell items to a shop at that shop's buy percentage of the item's value, unless the item has an override in that shop.
- An override applies only within the shop it is set in.

**S2 Shop rotations.** As a club admin, I want shop rotations with start and end dates, where a shop can appear in more than one rotation, so that I can set rotations up before they go live. *(shops)*
- A rotation only sets when its shops open and close.
- A shop's inventory is an ongoing list that carries over between rotations, and stock quantities are kept per shop, not per rotation.

**S12 Shop street position editor.** As a club admin, I want a drag-and-drop grid showing each lot on my club's street (club shops, player stalls, and filler buildings), so that I can set the shops' street positions visually instead of editing numbers on a form. *(shops)*
- Only club shops are reorderable; player stalls are shown as context and cannot be dragged.
- Dragging a shop onto another shop reorders the shop sequence.
- Saving writes street_position to each of the club's shops in the new order, starting at 0, and redirects back with a success message.
- Player stalls and shops of other clubs are not changed by saving.

