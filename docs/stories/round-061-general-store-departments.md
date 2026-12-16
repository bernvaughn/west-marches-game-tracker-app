## Round 61: General Store departments (2026-12-15)

**U373 Seeded General Store departments.** As a player browsing the General Store, I want its goods sorted into departments, so the shelves are easy to scan. *(shops)*
- A new club and the demo get ten departments on the General Store, in order: ammunition, packs and kits, spellcasting focus, alchemy, lighting, tools, containers, clothing, camp and food, writing. Every seeded item sits in one of them.
- Departments are club item tags, so admins can rename, reorder or remove them as for any shop.
- The command `seed_shop_departments (--club <slug> | --all) [--apply]` does the same for an existing club. It is a dry run without `--apply` and a second run changes nothing.
- The command never moves an item that already has a department tag. It never renames, removes or reorders a department and never un-retires a tag. It stops at 12 departments.
- The search box and the "I can afford" filter keep working with departments.
- Acceptance: after the command, the seeded General Store shows ten sections and no General section.

