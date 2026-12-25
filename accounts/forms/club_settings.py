"""Forms for club settings."""

from django import forms

from character_build import hit_points
from character_build.ability_methods import METHOD_LABELS
from character_build.models import ClubAbilityRules, HitPointRule
from core import dice
from items.models import ClubWeightSettings
from play_sessions.timefmt import timezone_choices as ps_timezone_choices

from ..features import FEATURES
from ..models import Club


class TimezoneChoiceField(forms.ChoiceField):
    """A time zone select built from the IANA database with friendly labels."""

    def __init__(self, **kwargs):
        kwargs.setdefault("label", "Time zone")
        kwargs.setdefault("help_text", "Session times are shown on this clock.")
        kwargs.setdefault("error_messages", {"invalid_choice": "Choose a time zone from the list."})
        super().__init__(**kwargs)


class ClubSettingsForm(forms.ModelForm):
    """Form for editing club settings (currently just time zone)."""

    timezone = TimezoneChoiceField()

    class Meta:
        model = Club
        fields = ["timezone"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Grouped choices; the saved zone stays selectable even when it is not listed.
        self.fields["timezone"].choices = ps_timezone_choices(extra=self.instance.timezone)
        self.fields["timezone"].initial = self.instance.timezone


class ClubWeightSettingsForm(forms.ModelForm):
    """Form for editing club weight settings."""

    class Meta:
        model = ClubWeightSettings
        fields = ["count_coin_weight"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["count_coin_weight"].help_text = (
            "Count coins toward carrying weight at 50 coins per pound. "
            "Uses the minimum number of physical coins (platinum, gold, silver, copper)."
        )


class PetSettingsForm(forms.ModelForm):
    """Form for the club's pet sale percentage (U282).

    pet_sale_percent is an explicit IntegerField (not the model field's own
    form field) so decimals such as "12.0" are rejected and the label reads
    "Pets sell for".
    """

    pet_sale_percent = forms.IntegerField(
        min_value=0,
        max_value=100,
        label="Pets sell for",
        help_text=(
            "Percent of a pet's value paid when a player sells it. "
            "Applies at the moment of sale. Earlier sales keep their stored percentage."
        ),
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 0, "max": 100}),
    )

    class Meta:
        model = Club
        fields = ["pet_sale_percent"]


class StartingLevelForm(forms.ModelForm):
    """Form for the club's suggested starting level and the switch that forces it."""

    starting_level = forms.IntegerField(
        min_value=1,
        max_value=20,
        label="Suggested starting level",
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 1, "max": 20}),
    )
    require_starting_level = forms.BooleanField(
        required=False,
        label="Require this level for new characters",
        help_text=(
            "When on, players cannot pick another level. Existing characters keep their level."
        ),
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )

    class Meta:
        model = Club
        fields = ["starting_level", "require_starting_level"]


class HitPointRuleForm(forms.Form):
    """The club rule for choosing hit points at level up."""

    CHOICES = [
        (HitPointRule.Method.ROLL, "Roll the hit die"),
        (HitPointRule.Method.FIXED, "Take the fixed value"),
        (HitPointRule.Method.BOTH, "Player chooses roll or fixed value"),
    ]

    hit_point_method = forms.ChoiceField(
        choices=CHOICES,
        label="Hit points",
        widget=forms.RadioSelect(attrs={"class": "form-check-input"}),
    )

    def __init__(self, club, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        self.fields["hit_point_method"].initial = hit_points.rule_for(club)

    def save(self):
        HitPointRule.objects.update_or_create(
            club=self.club, defaults={"method": self.cleaned_data["hit_point_method"]}
        )


class FeaturesForm(forms.Form):
    """Form for editing per-club feature toggles (U226, U227)."""

    def __init__(self, club, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        from ..features import feature_locked_by_plan, feature_switch_on

        self.locked_keys = set()
        for feature in FEATURES:
            field_name = f"feature_{feature.key}"
            locked = feature_locked_by_plan(club, feature.key)
            if locked:
                self.locked_keys.add(feature.key)
            self.fields[field_name] = forms.BooleanField(
                required=False,
                disabled=locked,
                label=feature.label,
                help_text=feature.hides,
                initial=feature_switch_on(club, feature.key),
                widget=forms.CheckboxInput(attrs={"class": "form-check-input", "role": "switch"}),
            )

    def changes(self):
        """Return (turn_on, turn_off) key lists compared with current state.

        A feature is "on" if its checkbox key is present in POST data (value "on").
        A feature is "off" if its checkbox key is absent from POST data.

        Returns:
            Tuple of (keys to turn on, keys to turn off).
        """
        from ..features import feature_switch_on

        turn_on = []
        turn_off = []
        for feature in FEATURES:
            if feature.key in self.locked_keys:
                continue
            field_name = f"feature_{feature.key}"
            posted_value = field_name in self.data
            current_value = feature_switch_on(self.club, feature.key)
            if posted_value and not current_value:
                turn_on.append(feature.key)
            elif not posted_value and current_value:
                turn_off.append(feature.key)
        return turn_on, turn_off


class RulesEditionForm(forms.ModelForm):
    """Form for the club's rules edition (U369). Writes only rules_edition."""

    class Meta:
        model = Club
        fields = ["rules_edition"]
        widgets = {"rules_edition": forms.Select(attrs={"class": "form-select"})}


class AbilityRulesForm(forms.ModelForm):
    """Form for the club's ability score methods, point buy budget and roll formula."""

    point_buy_budget = forms.IntegerField(
        min_value=0,
        max_value=54,
        label="Point buy budget",
        help_text="Points a player spends on scores 8 to 15. The default is 27.",
        widget=forms.NumberInput(attrs={"class": "form-control", "min": 0, "max": 54}),
    )
    roll_formula = forms.CharField(
        max_length=20,
        label="Roll formula",
        help_text="For example 3d6, 4d6kh3 (4d6, drop the lowest), 2d6+6 or 1d20.",
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )

    class Meta:
        model = ClubAbilityRules
        fields = [
            "roll_on",
            "array_on",
            "point_buy_on",
            "free_on",
            "point_buy_budget",
            "roll_formula",
        ]
        labels = {
            "roll_on": METHOD_LABELS["roll"],
            "array_on": METHOD_LABELS["array"],
            "point_buy_on": METHOD_LABELS["point_buy"],
            "free_on": METHOD_LABELS["free"],
        }
        widgets = {
            name: forms.CheckboxInput(attrs={"class": "form-check-input", "role": "switch"})
            for name in ("roll_on", "array_on", "point_buy_on", "free_on")
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The saved formula in words. Binding a POST does not change it.
        self.formula_words = dice.describe(self.instance.roll_formula)

    def clean_roll_formula(self):
        value = self.cleaned_data["roll_formula"]
        try:
            return dice.short(value)
        except dice.FormulaError as error:
            raise forms.ValidationError(str(error)) from error

    def clean(self):
        cleaned = super().clean()
        names = ("roll_on", "array_on", "point_buy_on", "free_on")
        if not any(cleaned.get(name) for name in names):
            # On a field, Django skips the model constraint check: one message shows.
            self.add_error("roll_on", "Turn on at least one method.")
        return cleaned
