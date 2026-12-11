"""Forms for club settings."""

from django import forms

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
        # timezone_choices returns (iana, friendly_label) pairs; stored value stays IANA
        self.fields["timezone"].choices = ps_timezone_choices()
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


class FeatureSwitchWidget(forms.CheckboxInput):
    """Checkbox widget styled as a Bootstrap form-switch."""

    template_name = "django/forms/widgets/checkbox.html"

    def __init__(self, **kwargs):
        attrs = {"class": "form-check-input", "role": "switch"}
        attrs.update(kwargs.get("attrs", {}))
        kwargs["attrs"] = attrs
        super().__init__(**kwargs)

    def value_from_datadict(self, data, files, name):
        """Return the raw string value so BooleanField.to_python can parse it.

        The template renders the checkbox before its hidden input, so when
        checked the browser sends "on" first; when unchecked only "0" is sent.
        BooleanField.to_python converts "on"->True and "0"->False.
        """
        value = data.get(name)
        if isinstance(value, str):
            return value
        return super().value_from_datadict(data, files, name)


class FeaturesForm(forms.Form):
    """Form for editing per-club feature toggles (U226, U227)."""

    def __init__(self, club, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        from ..features import feature_enabled

        for feature in FEATURES:
            field_name = f"feature_{feature.key}"
            self.fields[field_name] = forms.BooleanField(
                required=False,
                label=feature.label,
                help_text=feature.hides,
                initial=feature_enabled(club, feature.key),
                widget=FeatureSwitchWidget(),
            )

    def changes(self):
        """Return (turn_on, turn_off) key lists compared with current state.

        Returns:
            Tuple of (keys to turn on, keys to turn off).
        """
        from ..features import feature_enabled

        turn_on = []
        turn_off = []
        for feature in FEATURES:
            field_name = f"feature_{feature.key}"
            posted_value = self.cleaned_data.get(field_name, False)
            current_value = feature_enabled(self.club, feature.key)
            if posted_value and not current_value:
                turn_on.append(feature.key)
            elif not posted_value and current_value:
                turn_off.append(feature.key)
        return turn_on, turn_off
