## Round 161: A feature gives temp HP from a formula (2026-12-20)

**U845 A feature gives temporary hit points from a formula.** As a player with a feature such as Shifting, I want the sheet to show my temp HP and the play copy to give it in one tap, so that I do not work out the number myself. *(character_options, play_tracker)*

- A feature effect with target `temp_hp` and amount `proficiency_times` (1 to 5) or `fixed` (1 to 20) is accepted on a feature only.
- The sheet feature row shows "Temp HP 6 (2 x Proficiency bonus)" at level 5.
- The play copy box shows "Gain 6 temp HP". It keeps the higher number and does not stack.
