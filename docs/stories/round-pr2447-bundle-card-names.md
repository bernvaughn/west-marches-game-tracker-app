## Round PR2447: Bundle cards show the real name (2027-01-01)

**U2447 See what each bundle card changes.** As a club admin, I want each card in a bundle proposal to show the name of the thing it changes, so that I can tell 16 species updates apart. *(agent_access)*

- A card heading is the real name, not a temp id. A rename shows both names.
- The temp id stays as small muted text, because "Waiting for" lines cite it.
- The page header shows the bundle's own name when the proposer gave one.
- The message after approving one card, the bundle diff and the undo error use the same name.
- A bundle with a goal update can be approved and then undone.
