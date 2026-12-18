## Round 110: demo data for newer features (2026-12-18)

A fresh `seed_demo` fills the pages of the newer features, so they do not look empty.

**U708 See goals, rumours, parcels, wishes, picks, a wrap-up and a newsletter in the demo club.** As someone trying the demo club, I want those pages to hold data, so that I can see what each feature does. *(play_sessions)*
- The club has an open goal part way done, a finished goal with a reward, rumours, loot parcels, wishes, level picks, a saved wrap-up and a sent newsletter issue.
- Running `seed_demo` again adds none of them.

**U709 See invite links and a person waiting to join in the demo club.** As someone trying the demo club, I want invite links and a join request, so that I can see how people join. *(accounts)*
- The club has one live labelled link, one expired link and one confirmed person waiting to join.
- With `DEMO_MODE` on, none of them are seeded.

**U738 See an enchanted item, a deactivated member and a retired item in the demo club.** As someone trying the demo club, I want one of each, so that I can see the shop's remove-enchantment list, the People "Deactivated" state and the retired mark. *(accounts)*
- Borin holds a "Longsword +1", Dana is a deactivated member with the reason Left, and the "Faded guild token" is retired and held by Wren.
- Running `seed_demo` again adds none of them. With `DEMO_MODE` on, Dana is not seeded.
