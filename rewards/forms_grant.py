from django import forms
from django.forms import formset_factory
from django.utils import timezone

from accounts.features import feature_enabled
from items.models import Item
from ledger.coins import CoinsField
from ledger.services import Line
from play_sessions.core import club_zone, to_club_local
from player_characters.forms import BaseItemLineFormSet, ItemLineForm

BEFORE_NOTE = "Rewards from before joining the app"

ItemFormSet = formset_factory(
    ItemLineForm, formset=BaseItemLineFormSet, extra=2, max_num=22, validate_max=True
)


class GrantForm(forms.Form):
    coins = CoinsField(required=False, label="Coins")
    xp = forms.IntegerField(min_value=0, required=False, label="XP")
    points = forms.IntegerField(min_value=0, required=False, label="Downtime points")
    note = forms.CharField(max_length=200, label="Note")
    date = forms.DateField(label="Date", widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, data=None, *, reward_request, club):
        self.reward_request = reward_request
        self.points_on = feature_enabled(club, "downtime")
        session = reward_request.session
        if session is None:
            day = timezone.now().astimezone(club_zone(club)).date()
            note = BEFORE_NOTE
        else:
            day = to_club_local(club, session.starts_at).date()
            note = f"Rewards from {session.title}"
        initial = {
            "coins": reward_request.coins,
            "xp": reward_request.xp if reward_request.ask_xp else None,
            "points": reward_request.points if reward_request.ask_points else None,
            "note": note,
            "date": day,
        }
        super().__init__(data, initial=initial)
        if not self.points_on:
            del self.fields["points"]
        lines = list(reward_request.lines.all())
        self.text_lines = [line for line in lines if line.item_id is None]
        self.formset = ItemFormSet(
            data,
            prefix="items",
            initial=[
                {"item": line.item_id, "quantity": line.quantity}
                for line in lines
                if line.item_id is not None
            ],
            form_kwargs={
                "items": Item.objects.for_club(club).filter(retired=False),
                "club": club,
                "allow_enchanted": True,
            },
        )

    def is_valid(self):
        # Run both so every error shows at once.
        form_ok = super().is_valid()
        return self.formset.is_valid() and form_ok

    def grant_kwargs(self):
        data = self.cleaned_data
        lines = [
            Line(item=f.cleaned_data["item"], quantity=f.cleaned_data["quantity"])
            for f in self.formset.forms
            if f.cleaned_data.get("item") is not None
        ]
        return {
            "lines": lines,
            "coins": data.get("coins") or 0,
            "xp": data.get("xp") or 0,
            "points": data.get("points") or 0,
            "note": data["note"].strip(),
            "date": data["date"],
        }
