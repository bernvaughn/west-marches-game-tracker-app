"""Forms of the spell pick pages."""

from django import forms

from character_options import rules

LISTS = (("cantrip", "Cantrips"), ("spell", "Spells"))


def field_name(source_key, list_name):
    return f"pick-{source_key}-{list_name}"


class ChooseForm(forms.Form):
    """One group of checkboxes for each casting source and list."""

    def __init__(self, data=None, *, offers):
        """``offers`` is ``[(source, list, spells)]``: the spells not yet picked."""
        super().__init__(data)
        self.use_required_attribute = False
        self.names = {}
        for source, list_name, spells in offers:
            name = field_name(source.key, list_name)
            self.names[name] = (source.key, list_name)
            self.fields[name] = forms.MultipleChoiceField(
                choices=[(str(s.pk), s.name) for s in spells],
                widget=forms.CheckboxSelectMultiple,
                required=False,
                label=f"{source.label}: {dict(LISTS)[list_name].lower()}",
            )

    def picks(self):
        """Return the chosen ``(source_key, list, spell_id)`` triples."""
        out = []
        for name, (source_key, list_name) in self.names.items():
            for value in self.cleaned_data.get(name, []):
                out.append((source_key, list_name, int(value)))
        return out


class RemoveForm(forms.Form):
    note = forms.CharField(max_length=rules.NOTE_MAX, required=False)


def _label(spell, list_name):
    return f"{'Cantrip' if list_name == 'cantrip' else f'Level {spell.level}'}: {spell.name}"


class SwapForm(forms.Form):
    """Choose one pick to give up and one spell to take."""

    old = forms.ChoiceField(label="Spell to swap out", widget=forms.RadioSelect)
    new = forms.ChoiceField(label="Spell to swap in", widget=forms.RadioSelect)

    def __init__(self, data=None, *, old_picks, new_spells):
        """``old_picks`` is a list of picks. ``new_spells`` maps a list name to spells."""
        super().__init__(data)
        self.use_required_attribute = False
        self._old_spells = [p.spell for p in old_picks]
        self._new_spells = [s for spells in new_spells.values() for s in spells]
        self.fields["old"].choices = [(str(p.pk), _label(p.spell, p.list)) for p in old_picks]
        self.fields["new"].choices = [
            (str(s.pk), _label(s, name)) for name, spells in new_spells.items() for s in spells
        ]

    @property
    def old_rows(self):
        """Each swap-out radio paired with its spell."""
        return list(zip(self["old"], self._old_spells, strict=True))

    @property
    def new_rows(self):
        """Each swap-in radio paired with its spell."""
        return list(zip(self["new"], self._new_spells, strict=True))
