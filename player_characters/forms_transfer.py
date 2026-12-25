from django import forms

from ledger.coins import CoinsField

from .models import Character


class TransferForm(forms.Form):
    """Move coins and items from one character to another, with one note."""

    target = forms.ModelChoiceField(queryset=Character.objects.none(), required=False)
    coins = CoinsField(required=False, label="Coins")
    note = forms.CharField(max_length=500)

    def __init__(self, *args, club, source, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields["target"]
        field.label = "To character"
        field.queryset = (
            Character.objects.for_club(club)
            .living()
            .not_archived()
            .exclude(pk=source.pk)
            .select_related("owner__user")
            .order_by("name", "id")
        )
        field.label_from_instance = lambda c: (
            f"{c.name} ({c.owner.user.display_name or c.owner.user})"
        )
