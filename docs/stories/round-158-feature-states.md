## Round 158: Feature states and timed picks (2026-12-20)

**A116 An admin or agent gives a feature a state name and a choice timing.** As a club admin, I want to name a feature's on and off state and say when its pick is made, so Shifter, Tortle and Aasimar features fit the data. *(character_options)*

- A feature holds a state name of up to 30 characters, such as "Shifted".
- A feature's choice timing is "When the character is built", "At each use" or "After each long rest".
- A timed pick needs the choice kind option, skill, expertise or tool, and a count of 1.
- A "while the feature is on" effect needs a state name on its feature.

**U841 The sheet shows a while-on effect as a note and adds nothing to a total.** As a player, I want a while-on effect to appear as a note such as "While Shifted: AC +1", so my sheet numbers stay true to the character at rest. *(character_build)*

- A while-on effect adds nothing to any total.
- The sheet never fails on a feature with a while-on effect.

**U842 A play copy snapshot lists each feature state and each timed pick with the numbers they change.** As a player, I want my play copy to know each state and timed pick, so I can switch a state on and see the numbers change. *(play_tracker)*

- The snapshot lists every feature state by name.
- The snapshot lists every timed pick with the numbers it changes.
