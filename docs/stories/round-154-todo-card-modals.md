## Round 154: To-do card modals (2026-12-20)

**U835 To-do card modals keep their box.** As a player, I want the Sell junk and Buy healing potions rows to open a normal modal even before the card refresh lands so I can use them at once. *(accounts)*
- Opening either row before the lazy refresh finishes, or after it fails, shows the modal with its `.modal-content` box.
- Later modals on the page still open.
- The card root does not pass its `outerHTML` swap down to the rows inside it.
