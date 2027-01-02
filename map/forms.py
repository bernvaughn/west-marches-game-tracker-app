from django import forms

from play_sessions.core import club_today

from .models import BANDS, Encounter, HexMap, Location
from .terrain import Terrain

COLOUR_CHOICES = [
    ("", "Default"),
    ("red", "Red"),
    ("orange", "Orange"),
    ("yellow", "Yellow"),
    ("green", "Green"),
    ("teal", "Teal"),
    ("blue", "Blue"),
    ("purple", "Purple"),
    ("brown", "Brown"),
    ("grey", "Gray"),
    ("black", "Black"),
]


class MapForm(forms.ModelForm):
    class Meta:
        model = HexMap
        fields = ["name"]


class MapEditForm(forms.ModelForm):
    class Meta:
        model = HexMap
        fields = ["name", "archived"]


class LocationForm(forms.ModelForm):
    color = forms.ChoiceField(choices=COLOUR_CHOICES, required=False, label="Color")
    symbol = forms.CharField(max_length=2, required=False, strip=True)
    target_band = forms.ChoiceField(
        choices=[("", "None")] + [(b, f"CR {b}") for b, _ in BANDS],
        required=False,
        label="Target level",
    )

    class Meta:
        model = Location
        fields = [
            "name",
            "color",
            "symbol",
            "player_notes",
            "gm_notes",
            "target_band",
            "revealed_to_club",
        ]
        help_texts = {
            "revealed_to_club": (
                "Every character in the club sees this location and its tile, "
                "without finding it first."
            )
        }
        labels = {"revealed_to_club": "Shown to the whole club"}

    def __init__(self, *args, club=None, **kwargs):
        super().__init__(*args, **kwargs)
        if club is None or self.instance.pk is None:
            return
        from ledger.models import LootParcel

        parcels = LootParcel.objects.filter(
            club=club, given_out_wrapup__isnull=True
        ).select_related("location__tile__map")
        field = forms.ModelMultipleChoiceField(
            queryset=parcels,
            required=False,
            widget=forms.CheckboxSelectMultiple,
            label="Treasure here",
            help_text="Players never see this.",
        )
        here = self.instance.pk
        field.label_from_instance = lambda parcel: (
            f"{parcel.name} (now at {parcel.location.name})"
            if parcel.location_id and parcel.location_id != here
            else parcel.name
        )
        self.fields["treasure"] = field
        self.fields["treasure"].initial = [p.pk for p in parcels if p.location_id == here]

    def save_treasure(self):
        """Place the ticked parcels here and clear the unticked ones that were here."""
        if "treasure" not in self.fields:
            return
        field = self.fields["treasure"]
        ticked = self.cleaned_data["treasure"]
        open_parcels = field.queryset.model.objects.filter(
            pk__in=field.queryset.values("pk"), given_out_wrapup__isnull=True
        )
        ticked_ids = [p.pk for p in ticked]
        open_parcels.filter(location=self.instance).exclude(pk__in=ticked_ids).update(location=None)
        open_parcels.filter(pk__in=ticked_ids).update(location=self.instance)


class EncounterForm(forms.ModelForm):
    date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        required=False,
    )
    description = forms.CharField(widget=forms.Textarea, required=True)

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["date"].initial = club_today(club)

    class Meta:
        model = Encounter
        fields = ["date", "description"]


class TerrainForm(forms.Form):
    terrain = forms.ChoiceField(
        choices=[("", "None"), *Terrain.choices],
        required=False,
        label="Terrain",
        widget=forms.Select(attrs={"class": "form-select form-select-sm w-auto"}),
    )
