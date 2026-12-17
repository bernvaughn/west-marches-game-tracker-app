"""One form for the whole wrap-up: attendance, loot, XP, points, recap and map credit."""

from django import forms
from django.forms import formset_factory

from accounts.features import feature_enabled
from items.models import Item
from ledger.coins import CoinsField
from ledger.parcels import parcel_prefill
from ledger.services import Line
from map.models import Location, LocationCredit
from play_sessions.services_attendance import attendance_rows
from play_sessions.wrapup import WrapupData
from player_characters.forms import BaseItemLineFormSet, ItemLineForm

BLANK_ROWS = 2
MAX_ITEM_ROWS = 20
NO_ONE_PLAYED = "Tick at least one character who played."


class WrapupRow:
    """What the template needs for one character."""

    def __init__(self, character, player_name, form):
        self.character = character
        self.player_name = player_name
        self.played = form[f"c{character.pk}-played"]
        self.coins = form[f"c{character.pk}-coins"]
        self.xp = form[f"c{character.pk}-xp"]
        self.points = form.fields.get(f"c{character.pk}-points") and form[f"c{character.pk}-points"]
        self.formset = form.formsets[character.pk]


class WrapupForm(forms.Form):
    xp_all = forms.IntegerField(min_value=0, required=False, label="XP for everyone who played")
    recap = forms.CharField(widget=forms.Textarea(attrs={"rows": 5}), required=False)

    def __init__(self, data=None, *, session, club, parcel=None):
        super().__init__(data, initial={"recap": session.recap})
        self.session = session
        self.club = club
        self.formsets = {}
        self.rows = []
        self.points_on = feature_enabled(club, "downtime")
        self.map_on = feature_enabled(club, "map")

        if self.points_on:
            self.fields["points_all"] = forms.IntegerField(
                min_value=0, required=False, label="Downtime points for everyone who played"
            )
        if self.map_on:
            self.fields["locations"] = forms.ModelMultipleChoiceField(
                queryset=Location.objects.for_club(club),
                widget=forms.SelectMultiple,
                required=False,
                label="Locations to credit",
            )
            self.fields["credit_kind"] = forms.ChoiceField(
                choices=LocationCredit.Kind.choices,
                required=False,
                initial=LocationCredit.Kind.DISCOVERED,
                label="Credit as",
            )

        prefill = parcel_prefill(parcel) if parcel else None
        items = Item.objects.for_club(club).filter(retired=False)
        factory = formset_factory(
            ItemLineForm,
            formset=BaseItemLineFormSet,
            extra=BLANK_ROWS,
            max_num=MAX_ITEM_ROWS,
            validate_max=True,
        )
        line_initial = (
            [{"item": item, "quantity": qty} for item, qty in prefill["lines"]] if prefill else []
        )

        self.characters = {}
        for group in attendance_rows(session, club):
            for entry in group["characters"]:
                char = entry["character"]
                pk = char.pk
                self.characters[pk] = char
                self.fields[f"c{pk}-played"] = forms.BooleanField(
                    required=False, initial=entry["checked"], label="Played"
                )
                self.fields[f"c{pk}-coins"] = CoinsField(
                    required=False, initial=prefill["coins"] if prefill else None, label="Coins"
                )
                self.fields[f"c{pk}-xp"] = forms.IntegerField(
                    min_value=0, required=False, label="XP"
                )
                if self.points_on:
                    self.fields[f"c{pk}-points"] = forms.IntegerField(
                        min_value=0, required=False, label="Points"
                    )
                self.formsets[pk] = factory(
                    data,
                    prefix=f"items_{pk}",
                    initial=line_initial,
                    form_kwargs={"items": items, "club": club, "allow_enchanted": True},
                )
                self.rows.append(WrapupRow(char, group["player_name"], self))

    def clean(self):
        cleaned = super().clean()
        if not any(cleaned.get(f"c{pk}-played") for pk in self.characters):
            self.add_error(None, NO_ONE_PLAYED)
        for pk, formset in self.formsets.items():
            if not formset.is_valid():
                name = self.characters[pk].name
                messages = list(formset.non_form_errors())
                for sub in formset.forms:
                    messages.extend(sub.non_field_errors())
                    for errs in sub.errors.values():
                        messages.extend(errs)
                detail = " ".join(messages) or "Check the items."
                self.add_error(None, f"{name}: {detail}")
        return cleaned

    def wrapup_data(self):
        cleaned = self.cleaned_data
        xp_all = cleaned.get("xp_all") or 0
        points_all = cleaned.get("points_all") or 0
        data = WrapupData(recap=cleaned.get("recap", ""))
        for pk, char in self.characters.items():
            played = bool(cleaned.get(f"c{pk}-played"))
            data.played[char] = played
            if not played:
                continue
            lines = []
            coins = cleaned.get(f"c{pk}-coins") or 0
            if coins > 0:
                lines.append(Line(coins=coins))
            for sub in self.formsets[pk].forms:
                item = sub.cleaned_data.get("item")
                if item is not None:
                    lines.append(Line(item=item, quantity=sub.cleaned_data["quantity"]))
            if lines:
                data.loot[char] = lines
            xp = cleaned.get(f"c{pk}-xp")
            xp = xp_all if xp is None else xp
            if xp > 0:
                data.xp[char] = xp
            if self.points_on:
                points = cleaned.get(f"c{pk}-points")
                points = points_all if points is None else points
                if points > 0:
                    data.points[char] = points
        if self.map_on:
            kind = cleaned.get("credit_kind") or LocationCredit.Kind.DISCOVERED
            data.map_credits = [(loc, kind) for loc in cleaned.get("locations", [])]
        return data
