## Round 150: Weapon stats and attacks (2026-12-20)

**U822 A club admin sets a weapon's damage, properties, range and category.** As a club admin, I want to set weapon stats on a catalogue item so characters can use it during play. *(items)*

- A weapon can store damage, properties, range, versatile dice and mastery.
- Invalid weapon stats produce errors on the relevant fields. Existing items keep their data when the weapon fields are added.
- The item form lets a club admin edit weapon stats. Enchanted copies inherit the stats from their base item.

**U823 SRD weapons come with their damage, properties, range and category.** As a club admin, I want existing SRD weapons to get the stats for my club's rules edition. *(items)*

- Seeding and catch-up fill existing SRD weapons that have blank weapon fields.
- The stats are for the club's edition. Mastery appears only in 2024.
- Catch-up preserves custom stats and creates no items.

**U824 My character's weapons give attack rows with bonus and damage.** As a player, I want to read attack and damage values for my weapons during play. *(character_build)*

- Each row shows the weapon name, attack bonus, damage and properties.
- Melee uses Strength, ranged uses Dexterity, and finesse uses the better modifier.
- The attack bonus always includes proficiency. The breakdown shows the proficiency bonus so players can subtract it when needed.
- A +1, +2 or +3 item tag adds that bonus to attack and damage.
