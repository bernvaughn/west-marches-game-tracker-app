"""Forms for character options admin."""

from django import forms

from character_options.editions import BOTH, EDITION_CHOICES
from character_options.kinds import get_kind
from character_options.models import HIT_DICE
from character_options.services import create_option
from player_characters import portraits

EDITION_HELP = (
    "Under 2014 rules only 2014 and Both rows are offered to new characters. "
    "Existing characters keep what they have."
)


def edition_field():
    """Return the Edition select shared by the option admin forms."""
    return forms.ChoiceField(
        choices=EDITION_CHOICES,
        required=False,
        initial=BOTH,
        label="Edition",
        help_text=EDITION_HELP,
        widget=forms.Select(attrs={"class": "form-select", "aria-describedby": "id_edition_help"}),
    )


class OptionForm(forms.Form):
    """Form for creating/editing a character option (species, class, background)."""

    name = forms.CharField(
        max_length=60,
        strip=True,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Name"}),
    )

    edition = edition_field()

    hit_die = forms.TypedChoiceField(
        choices=[("", "Not set"), *HIT_DICE],
        coerce=int,
        empty_value=None,
        required=False,
        label="Hit die",
        help_text="Hit points for each level of this class. Leave blank if you do not know it yet.",
        widget=forms.Select(attrs={"class": "form-select", "aria-describedby": "id_hit_die_help"}),
    )

    speed = forms.IntegerField(
        required=False,
        min_value=0,
        max_value=120,
        label="Speed (feet)",
        help_text="Walking speed in feet. Leave blank if you do not know it yet.",
        widget=forms.NumberInput(
            attrs={"class": "form-control", "aria-describedby": "id_speed_help"}
        ),
    )

    portrait_set = forms.ChoiceField(
        choices=[("", "Same name as the species"), *portraits.SPECIES_SETS],
        required=False,
        label="Portrait set",
        help_text="Characters of this species pick portraits from this set.",
        widget=forms.Select(
            attrs={"class": "form-select", "aria-describedby": "id_portrait_set_help"}
        ),
    )

    def __init__(self, *args, club=None, kind_slug=None, instance=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        self.kind_slug = kind_slug
        self.instance = instance
        kind = get_kind(kind_slug)
        self.fields["name"].label = kind.singular
        if instance:
            self.fields["name"].initial = instance.name
            self.fields["edition"].initial = instance.edition
            if kind_slug == "classes":
                self.fields["hit_die"].initial = instance.hit_die
            elif kind_slug == "species":
                self.fields["speed"].initial = instance.speed
                self.fields["portrait_set"].initial = instance.portrait_set
        if kind_slug != "classes":
            del self.fields["hit_die"]
        if kind_slug != "species":
            del self.fields["speed"]
            del self.fields["portrait_set"]

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Name is required.")

        kind = get_kind(self.kind_slug)
        model = kind.model

        # Check for case-insensitive duplicate in the same club, excluding self
        queryset = model.objects.for_club(self.club).filter(name__iexact=name)
        if self.instance:
            queryset = queryset.exclude(pk=self.instance.pk)

        if queryset.exists():
            raise forms.ValidationError(f"A {kind.singular.lower()} named {name} already exists.")

        return name

    def save(self, commit=True):
        """Create or update the option."""
        name = self.cleaned_data["name"]
        edition = self.cleaned_data.get("edition") or BOTH

        if self.instance:
            self.instance.name = name
            self.instance.edition = edition
            update_fields = ["name", "edition"]
            if self.kind_slug == "species":
                self.instance.portrait_set = self.cleaned_data["portrait_set"]
                self.instance.speed = self.cleaned_data["speed"]
                update_fields.extend(["portrait_set", "speed"])
            if commit:
                self.instance.save(update_fields=update_fields)
            return self.instance
        else:
            option = create_option(self.kind_slug, self.club, name, edition=edition)
            if self.kind_slug == "classes":
                option.hit_die = self.cleaned_data.get("hit_die")
                option.save(update_fields=["hit_die"])
            elif self.kind_slug == "species":
                option.portrait_set = self.cleaned_data["portrait_set"]
                option.speed = self.cleaned_data["speed"]
                option.save(update_fields=["portrait_set", "speed"])
            return option
