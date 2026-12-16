## Round 54: trait pills (2026-12-14)

**U322 Item traits as colored pills.** As anyone looking at an item, I want its traits shown as pills, so they are easy to read and look the same everywhere. *(items)*
- Each trait shows as its own pill wherever traits appear: item details pop-up and page, character item card, both item pickers, the catalogue, and the agent proposal page. Enchanted items show the merged traits.
- Traits are stored as comma separated text. Saving from a form or an agent proposal joins a list; it never stores a printed list. Editing stays a text field.
- Each trait has a stable default color from a fixed palette, with readable contrast. The pill always shows the trait name, so color never carries the meaning alone.
- Club settings has a "Trait colors" section. A club admin picks a palette color for a trait or resets it to the default. Matching ignores case. Each club has its own colors.
- Item tags (shop departments, buy lists) do not change. It fits 390 and 1280 wide.
- Superseded by U323: traits are retired in favor of tags, so the trait pills and the "Trait colors" section are not built.

**U323 One list of labels on items.** As a club admin, I want one list of labels on items (tags), so I do not keep traits and tags in step. *(items)*
- A migration turns each trait of an item or enchantment into a tag of that club. Names match ignoring case and reuse existing tags. A retired tag is reused and stays retired.
- A value in brackets goes into the description and the rest is the tag: "Thrown (range 20/60)" becomes the tag "Thrown" and "range 20/60" is added to the description. A trait longer than 40 characters goes into the description. No text is lost.
- An enchantment trait becomes a tag the enchanted item gains. The enchantment's require rules do not change.
- The migration prints, per club, the tags it created and the existing tags that gained items.
- The item form, enchantment form and admin no longer have a traits field.

**A73 Agents propose item tags.** As a club admin's agent, I want to propose "tags" on an item instead of "traits". A tag that does not exist yet is shown in the proposal and created only when an admin approves. *(agent_access, items)*

