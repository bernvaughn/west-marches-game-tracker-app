"""The form of a hand of option cards: the ticked keys and one note."""

from character_options import rules


class HandForm:
    """Read the ticked option keys and the note of one hand.

    Not a Django form: it keeps the posted order of the ticks and refuses a repeat,
    which a MultipleChoiceField would drop without a word.
    """

    def __init__(self, data, options, open_count, prefix):
        self.keys = [k.strip() for k in data.getlist(f"{prefix}-value") if k.strip()]
        self.note = (data.get(f"{prefix}-note") or "").strip()
        self.errors = []
        known = {o.key for o in options}
        if not self.keys:
            self.errors.append("Pick a card first.")
        if any(k not in known for k in self.keys):
            self.errors.append("That option is not on offer. Pick a card from the hand.")
        if len(set(self.keys)) != len(self.keys):
            self.errors.append("You cannot pick the same option twice.")
        if len(self.keys) > open_count:
            noun = "pick" if open_count == 1 else "picks"
            self.errors.append(f"You have {open_count} {noun} to make. Untick a card first.")
        if len(self.note) > rules.NOTE_MAX:
            self.errors.append(f"The note can have at most {rules.NOTE_MAX} characters.")

    def is_valid(self):
        return not self.errors

    def cleaned_keys(self):
        """Return the ticked keys in the order they were posted."""
        return list(self.keys)
