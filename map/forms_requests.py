from django import forms

from play_sessions.core import club_today


class _CharactersMixin(forms.Form):
    characters = forms.ModelMultipleChoiceField(
        queryset=None, widget=forms.CheckboxSelectMultiple, required=True
    )
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    note = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), required=False)

    def __init__(self, *args, club, characters_qs, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["date"].initial = club_today(club)
        self.fields["characters"].queryset = characters_qs


class VisitRequestForm(_CharactersMixin):
    q = forms.IntegerField(label="Column", help_text="Find them under the tile's name on its page.")
    r = forms.IntegerField(label="Row", help_text="Find them under the tile's name on its page.")
    field_order = ["q", "r", "characters", "date", "note"]

    def __init__(self, *args, fixed_tile=False, **kwargs):
        super().__init__(*args, **kwargs)
        if fixed_tile:
            self.fields["q"].widget = forms.HiddenInput()
            self.fields["r"].widget = forms.HiddenInput()


class CreditRequestForm(_CharactersMixin):
    pass
