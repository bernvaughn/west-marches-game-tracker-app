## Round 79: item tags use spaces (2026-12-16)

**U519 Item tags use spaces.** As a club admin, I want tag names to use spaces instead of underscores, so tags read well. *(items, agent_access)*
- Saving a tag turns underscores into single spaces and collapses repeated spaces, from the tag form, the Django admin, an approved agent proposal and the seeds.
- Migration 0024 renames tags that use underscores. If the spaced name already exists in the club (ignoring case), items, enchantment rules, shop departments, buy lists and adventure gates move to the existing tag, then the old tag is removed.
- The seeds use `giant slayer`, `dragon slayer` and `flame tongue`; re-running a seed adds no duplicate tag, changes no existing enchantment and does not recreate a tag an owner deleted. Pending proposals filed with the old underscore spelling still approve after the migration.

