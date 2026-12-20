## Round 152: More species portraits (2026-12-20)

**U830 Twelve more species have five portraits.** As a player, I want five portraits for my species so I can choose one that fits my character. *(player_characters)*
- Aasimar, Aarakocra, Changeling, Firbolg, Genasi, Kalashtar, Kenku, Khoravar, Shifter, Tabaxi, Tortle and Warforged each get five new portraits. Each of the 60 keys has an SVG file.
- Each key contains only the species and variant number, as in `tabaxi_1`. Variants differ in head shape, hair, feathers or fur, build, age, clothing or gear. Each variant suits multiple classes.
- Each SVG has a `0 0 120 160` viewBox and one path with `id="art"`. The path shows the head and shoulders at the bottom edge and uses the current text colour. The SVG contains no strokes or text.
- Silhouettes remain recognisable at small sizes. Aasimar have a halo or glow shape. Aarakocra and Kenku have a beak and feathers. Changelings have a plain face. Firbolgs have a large build and nose. Genasi have an elemental crest. Kalashtar have a calm brow. Khoravar have pointed ears. Shifters have fangs and ears. Tabaxi have cat ears and a tail line. Tortles have a shell. Warforged have plates and a visor.
- Every Genasi variant suits all four elements. The tint can represent the element.

**U831 A species gets its portrait set by name.** As a player, I want my species to get its portrait set automatically so I can choose a portrait without asking a club admin. *(character_options)*
- A club species whose name matches a portrait set gets that set automatically.
- The match ignores case, spaces, punctuation and edition labels such as "2024" and "SRD".
- "Changeling 2024", "changeling" and "Changeling (SRD)" all get the Changeling set.
- A club admin's explicit link on the species takes precedence over the name match.
