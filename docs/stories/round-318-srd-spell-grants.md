## Round 318: SRD spell grants for every club (2026-12-25)

A new club and the demo club start with the SRD spell grants of species and subclass features.

**U1552 A club starts with the SRD spell grants.** As a game master, I want a new club to hold the spells that species and subclass features grant, so that I do not enter them by hand. *(spells)*
- A new club holds the grants of Elf, Gnome and Tiefling features and of four subclasses.
- A second seed run adds no grant.
- A grant the club edited or removed stays as the club left it.

**U1553 A Circle of the Land druid picks a land.** As a player, I want to choose arid, polar, temperate or tropical land for my Circle of the Land druid, so that the sheet shows that land's Circle spells. *(spells)*
- The Circle of the Land Spells feature has four land options, each with its six grants.
- An existing club with the old feature gets the options and grants when the catch-up runs; a second run adds nothing.
- A druid at level 5 who picks Polar Land sees Fog Cloud, Hold Person, Ray of Frost and Sleet Storm.

**U1554 An existing club catches up on the SRD spell grants.** As a club admin, I want a command that adds the SRD spell grants to my older club, so that I get them without entering them by hand. *(spells)*
- A dry run lists what it would add and writes nothing.
- `--apply` adds grants to empty slots and records the catch-up.
- A second run skips the club unless `--force` is given, and `--force` fills only empty slots.
