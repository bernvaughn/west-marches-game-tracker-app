## Round 140: Class pool uses from the level table (2026-12-20)

**U795 Level table uses and class pools.** As a club admin, I want a feature to take its uses from the level table and name a class pool, so players see Rage or Sorcery Points as circle boxes. *(character_options, play_tracker)*
- The editor offers the uses kind Level table and a Class pool list. The rule refuses a first column that is not 0 to 30 or Unlimited, and a pool without uses.
- The sheet shows the count at the feature's class level, for example "5 uses (Sorcery Points), long rest".
- A new play copy shows a box with the count at the class level, not the total level.
- A play copy saved before this change still loads.

**A111 Agent proposes level table uses and a pool.** As an agent, I want to propose a feature with table uses and a pool, so the club admin can approve it. *(agent_access)*
- `propose_option_feature` and `propose_option_feature_update` take `uses_kind` table and `resource`. A bad pool is refused.
- `list_option_features` rows show `resource`.
