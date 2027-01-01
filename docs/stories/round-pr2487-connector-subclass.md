## Round PR2487: Connector shows the subclass (2027-01-01)

**U2487 The connector shows the subclass in the class text.** As a GM using an agent, I want `class_summary` to show "Barbarian (Path of the World Tree)", so that I see the subclass without opening the sheet. *(agent_access)*

- `list_characters` and `get_character` show the subclass in brackets after its class.
- `char_class` stays the plain class name.
- Picking a subclass adds no level history row.
