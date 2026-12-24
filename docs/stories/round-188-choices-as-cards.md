## Round 188: choices as cards (2026-12-23)

The Choices page becomes a deck of cards with hands of options and stacks for long lists.

**U936 Choices as cards on the design reference page.** As a site admin, I want to see the new choice cards on the design reference page, so that the look is fixed before the pages use it. *(accounts)*
- The design reference page shows the deck card, the progress bar, a hand and a stack.
- Option cards are real radios or checkboxes in a label, in a fieldset with a legend.
- Each new component has a section on the page and in `DESIGN_SYSTEM.md`.

**U937 Make choices one card at a time.** As a player, I want to see one choice card at a time, so that I am not faced with every form at once. *(character_build)*
- The deck shows one card for each feature with open picks, with "Pick 1 of 4" or "Pick 3".
- A progress bar and "3 of 9" count cards, not slots.
- A reload or a shared link opens the same card. A card not in this deck gives 404.
- "See all choices" opens the long page, which works as today.

**U938 Set a choice aside and come back to it in the deck.** As a player, I want to set a card aside and come back to it, so that I can decide later. *(character_build)*
- "Decide later" puts every open slot of the card in Decide later and moves it to the back.
- "Put back" returns the card to the open cards.
- When no card is open, the deck opens the summary.

**U939 Move between choice cards by swipe and by arrow keys.** As a player, I want to move between cards by swipe or arrow keys, so that I can go through the deck fast. *(character_build)*
- A swipe left of 60px or more on the deck card shows the next card. A swipe right shows the card before.
- Left and right arrow keys follow Back and Next, unless focus is in a form control.
- Focus moves to the card heading after each move.

**U940 Pick from a hand of option cards.** As a player, I want to pick from a hand of option cards, so that I can see what each option does. *(character_build)*
- A choice with 8 options or fewer shows a hand of option cards.
- Each card shows the name, a plain line and a rule label, and is at least 44 by 44 px.
- The form works with JavaScript off. Every pick goes through the server checks of today.
- A pick that can be undone shows "Undo", which returns to the card.

**U941 Several picks of one kind on one card.** As a player, I want to make several picks of one kind on one card, so that I see how many picks are left. *(character_build)*
- A feature with several picks is one card with checkboxes and a countdown, "Pick 2 more".
- Fewer ticks than picks saves what is ticked, and the card stays open.
- More ticks than open picks is an error, and nothing is saved.
- One optional note goes on every pick of that confirm.

**U942 Stacks and search for a long list of options.** As a player, I want to see a long list of options in stacks with a search box, so that I can find an option without a long scroll. *(character_build)*
- A choice with more than 8 options shows stacks by group, such as Simple and Martial.
- One stack opens at a time. A search box filters the options.
- Fewer than 2 groups shows one searchable list.
- With JavaScript off, every group shows as a heading with its cards.

**U943 A plain line and a rule label on each option.** As a player, I want to read a plain line and a rule label on each option, so that I understand a choice without the rule book. *(character_build)*
- An option shows one plain sentence of 20 words or fewer, and a rule label of 5 words or fewer.
- Skills, weapon masteries, fighting styles and origin feats have their own lines.
- Other options show the first sentence of the description, or no line.

**U944 A club admin edits the plain line, the rule label and the good first pick mark.** As a club admin, I want to edit the plain line, rule label and good first pick mark of an option, so that my club's options read well for new players. *(character_options)*
- The feat, subclass and feature option forms have the three fields.
- A change to these fields does not mark an SRD option "SRD, edited".

**U945 A "Good first pick" tag on an option.** As a player, I want to see a "Good first pick" tag on an option, so that I know a safe choice when I am new. *(character_build)*
- The tag shows when the option has the mark, or when the feature recommends the option by name.
- The 2024 Human "Versatile" feature recommends Skilled. Each "Epic Boon" feature recommends its class's boon.

**U946 A summary of every pick after the last card.** As a player, I want to see a summary of every pick after the last card, so that I can check and change my picks. *(character_build)*
- After the last card, a summary lists every pick, with a way to change each one.
- The summary lists the cards set aside, with a link to each.

**U947 The deck in guided set-up.** As a player, I want to meet the deck in guided set-up and on my sheet, so that I use the same page everywhere. *(character_build)*
- The set-up step, the sheet, the dashboard and the Ability scores page open the deck.
- A character who cannot pick sees the block reason of today and no forms.

**U948 Choice cards on a computer.** As a player, I want to see the cards in two columns on a computer, so that the wide screen is used well. *(character_build)*
- At 992px and wider, the deck and the pick page show in two columns.
- With JavaScript off, "Open this card" works as on a phone.

**U949 Short animations for choice cards.** As a player, I want to see short animations when I pick and move, so that the page feels alive. *(character_build)*
- Picking a card and moving between cards have short animations.
- With reduced motion on, nothing moves.

**U1063 Change a saved pick from the deck.** As a player, I want to change a saved pick from its card, so that I need not leave the deck to change my mind. *(character_build)*
- A done card shows "Change this pick" when I may undo every saved pick on it. The link opens the pick page with them selected. They are replaced only when I confirm; if I leave, they stay saved.
- Long option names break inside the cards and pick pages, and the deck controls are 44px tall.
