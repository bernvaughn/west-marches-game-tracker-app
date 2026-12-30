# SRD feature options

**U2377 See which feature options the club edited.** As a player or club admin, I want to see which choices come from the SRD and which ones my club changed. *(character_options, character_build, agent_access)*

- The builder and admin editor show “SRD” on built-in options and “SRD, edited” after a name, description or effect change.
- Existing clubs can mark matching choices on SRD features in both editions by running the seed again.
- The seed reports edited options and keeps their effects, even when the club cleared them.
- Agents can read both marks on each option with `list_option_features`.
