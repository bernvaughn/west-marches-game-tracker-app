## Round 83: agents propose tags (2026-12-16)

**A90 Agents propose a new tag, retiring a tag and deleting an unused tag.** As a club admin, I want my agent to propose tag changes that I approve, so tags stay tidy without me typing each one. *(agent_access, items)*
- `propose_tag` makes a lower-case tag. A name that exists, ignoring case, is refused when proposed and when approved.
- `propose_tag_retire` and `propose_tag_delete` work only on a club admin's connection. A game master's connection can propose a new tag only.
- A delete is refused, when proposed and again when approved, if an item (retired too), an enchantment rule, a shop department, a buy list entry, an adventure choice gate or another pending proposal uses the tag.
- A refused approval changes nothing and the proposal stays pending. A club admin can still delete a used tag in the app.
- A bundle can hold `new_tags`. Items and enchantments in the same bundle use them, so one approval creates each tag once and tags the items. Approval, "Waiting for" and undo follow tag name order.

