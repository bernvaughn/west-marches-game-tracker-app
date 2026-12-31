"""Forms for character options admin."""

from django import forms

from character_options import movement
from character_options.editions import BOTH, EDITION_CHOICES
from character_options.kinds import get_kind
from character_options.models import HIT_DICE, PROMPT_FIELDS, split_prompts
from character_options.services import create_option
from character_options.srd_edits import RANGE_FIELDS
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


RANGE_LIMITS = {
    "usual_height_min_in": 360,
    "usual_height_max_in": 360,
    "usual_weight_min_lb": 5000,
    "usual_weight_max_lb": 5000,
}
RANGE_PAIRS = (
    ("height", "usual_height_min_in", "usual_height_max_in"),
    ("weight", "usual_weight_min_lb", "usual_weight_max_lb"),
)
MAX_PROMPTS = 5
MAX_PROMPT_CHARS = 200


def range_pair_error(noun, lowest, highest):
    """Return ``(end, message)`` when a usual range is not valid, else None.

    `end` is "low" or "high": the end the message belongs to.
    """
    if (lowest is None) != (highest is None):
        return (
            "high" if lowest is not None else "low",
            f"Enter both the lowest and highest {noun}, or neither.",
        )
    if lowest is not None and lowest > highest:
        return "low", f"The lowest {noun} must not be above the highest."
    return None


def clean_prompt_lines(lines):
    """Strip and drop blank prompts. Raise ValueError when the list breaks a limit."""
    lines = [line.strip() for line in lines if line.strip()]
    if len(lines) > MAX_PROMPTS:
        raise ValueError(f"Enter at most {MAX_PROMPTS} prompts.")
    if any(len(line) > MAX_PROMPT_CHARS for line in lines):
        raise ValueError(f"Keep each prompt to {MAX_PROMPT_CHARS} characters or fewer.")
    return lines


def _range_field(label, maximum):
    """Return an optional whole-number box for one end of a usual range."""
    return forms.IntegerField(
        required=False,
        min_value=1,
        max_value=maximum,
        label=label,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )


class PromptField(forms.CharField):
    def __init__(self, label):
        super().__init__(
            label=label,
            required=False,
            help_text=(
                "One question or sentence starter per line. "
                "Players see these as ideas under the field."
            ),
            widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        )

    def clean(self, value):
        try:
            lines = clean_prompt_lines(split_prompts(super().clean(value)))
        except ValueError as error:
            raise forms.ValidationError(str(error)) from error
        return "\n".join(lines)


class OptionForm(forms.Form):
    """Form for creating/editing a character option (species, class, background)."""

    name = forms.CharField(
        max_length=60,
        strip=True,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Name"}),
    )

    summary = forms.CharField(
        max_length=120,
        required=False,
        strip=True,
        label="Plain line",
        help_text="One short line for a player who is new to D&D.",
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 2,
                "maxlength": 120,
                "aria-describedby": "id_summary_help",
            }
        ),
    )

    def clean_summary(self):
        """Collapse whitespace so a pasted multi-line line stays one line."""
        value = self.cleaned_data.get("summary", "")
        return " ".join(value.split())

    edition = edition_field()

    personality_traits_prompts = PromptField("Personality trait prompts")
    ideals_prompts = PromptField("Ideal prompts")
    bonds_prompts = PromptField("Bond prompts")
    flaws_prompts = PromptField("Flaw prompts")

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

    sizes = forms.MultipleChoiceField(
        choices=movement.SIZES,
        required=False,
        label="Size",
        help_text="Tick one size. Tick two or more to let the player choose.",
        widget=forms.CheckboxSelectMultiple(attrs={"aria-describedby": "id_sizes_help"}),
    )

    usual_height_min_in = _range_field(
        "Lowest height (inches)", RANGE_LIMITS["usual_height_min_in"]
    )
    usual_height_max_in = _range_field(
        "Highest height (inches)", RANGE_LIMITS["usual_height_max_in"]
    )
    usual_weight_min_lb = _range_field("Lowest weight (lb)", RANGE_LIMITS["usual_weight_min_lb"])
    usual_weight_max_lb = _range_field("Highest weight (lb)", RANGE_LIMITS["usual_weight_max_lb"])

    portrait_set = forms.ChoiceField(
        choices=[("", "Same name as the species"), *portraits.SPECIES_SETS],
        required=False,
        label="Portrait set",
        help_text="Characters of this species pick portraits from this set.",
        widget=forms.Select(
            attrs={"class": "form-select", "aria-describedby": "id_portrait_set_help"}
        ),
    )

    for _kind, _label in movement.SPEED_KINDS:
        locals()[f"{_kind}_speed"] = forms.IntegerField(
            required=False,
            min_value=0,
            max_value=movement.MAX_FEET,
            label=f"{_label} speed (feet)",
            widget=forms.NumberInput(
                attrs={"class": "form-control", "aria-describedby": f"id_{_kind}_speed_help"}
            ),
        )
        locals()[f"{_kind}_walk"] = forms.BooleanField(
            required=False,
            label="Equal to walking speed",
            widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
        )
    del _kind, _label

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
            self.fields["summary"].initial = instance.summary
            if kind_slug == "classes":
                self.fields["hit_die"].initial = instance.hit_die
            elif kind_slug == "species":
                self.fields["speed"].initial = instance.speed
                self.fields["portrait_set"].initial = instance.portrait_set
                for name in RANGE_FIELDS:
                    self.fields[name].initial = getattr(instance, name)
                self.fields["sizes"].initial = list(instance.sizes or [])
                stored = instance.speeds if isinstance(instance.speeds, dict) else {}
                for speed_kind, _label in movement.SPEED_KINDS:
                    value = stored.get(speed_kind)
                    if value == movement.WALK:
                        self.fields[f"{speed_kind}_walk"].initial = True
                    elif isinstance(value, int):
                        self.fields[f"{speed_kind}_speed"].initial = value
        if kind_slug != "classes":
            del self.fields["hit_die"]
        if kind_slug != "species":
            del self.fields["speed"]
            del self.fields["portrait_set"]
            del self.fields["sizes"]
            for name in RANGE_FIELDS:
                del self.fields[name]
            for speed_kind, _label in movement.SPEED_KINDS:
                del self.fields[f"{speed_kind}_speed"]
                del self.fields[f"{speed_kind}_walk"]

        for name in PROMPT_FIELDS.values():
            if kind_slug != "backgrounds":
                del self.fields[name]
            elif instance:
                self.fields[name].initial = getattr(instance, name)

    def prompt_fields(self):
        return [self[name] for name in PROMPT_FIELDS.values()]

    def apply_prompts(self, background):
        changed = []
        for field in PROMPT_FIELDS.values():
            value = self.cleaned_data[field]
            if getattr(background, field) != value:
                setattr(background, field, value)
                changed.append(field)
        return changed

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

    def clean(self):
        cleaned = super().clean()
        if self.kind_slug != "species":
            return cleaned
        for noun, low, high in RANGE_PAIRS:
            if low in self.errors or high in self.errors:
                continue
            found = range_pair_error(noun, cleaned.get(low), cleaned.get(high))
            if found:
                self.add_error(low if found[0] == "low" else high, found[1])
        raw = {}
        for kind, _label in movement.SPEED_KINDS:
            feet = cleaned.get(f"{kind}_speed")
            if feet is not None and cleaned.get(f"{kind}_walk"):
                self.add_error(
                    f"{kind}_speed", "Enter feet or tick Equal to walking speed, not both."
                )
            elif cleaned.get(f"{kind}_walk"):
                raw[kind] = movement.WALK
            else:
                raw[kind] = feet
        if not self.errors:
            try:
                cleaned["sizes"] = movement.clean_sizes(cleaned.get("sizes") or [])
                cleaned["speeds"] = movement.clean_speeds(raw)
            except ValueError as error:
                raise forms.ValidationError(str(error)) from error
        return cleaned

    def save(self, commit=True):
        """Create or update the option."""
        name = self.cleaned_data["name"]
        edition = self.cleaned_data.get("edition") or BOTH

        if self.instance:
            self.instance.name = name
            self.instance.edition = edition
            self.instance.summary = self.cleaned_data.get("summary", "")
            update_fields = ["name", "edition", "summary"]
            if self.kind_slug == "species":
                self.instance.portrait_set = self.cleaned_data["portrait_set"]
                self.instance.speed = self.cleaned_data["speed"]
                self.instance.sizes = self.cleaned_data["sizes"]
                self.instance.speeds = self.cleaned_data["speeds"]
                for name in RANGE_FIELDS:
                    setattr(self.instance, name, self.cleaned_data[name])
                update_fields.extend(["portrait_set", "speed", "sizes", "speeds", *RANGE_FIELDS])
            elif self.kind_slug == "backgrounds":
                update_fields.extend(self.apply_prompts(self.instance))
            if commit:
                self.instance.save(update_fields=update_fields)
            return self.instance
        else:
            option = create_option(
                self.kind_slug,
                self.club,
                name,
                edition=edition,
                summary=self.cleaned_data.get("summary", ""),
            )
            if self.kind_slug == "classes":
                option.hit_die = self.cleaned_data.get("hit_die")
                option.save(update_fields=["hit_die"])
            elif self.kind_slug == "species":
                option.portrait_set = self.cleaned_data["portrait_set"]
                option.speed = self.cleaned_data["speed"]
                option.sizes = self.cleaned_data["sizes"]
                option.speeds = self.cleaned_data["speeds"]
                for name in RANGE_FIELDS:
                    setattr(option, name, self.cleaned_data[name])
                option.save(
                    update_fields=["portrait_set", "speed", "sizes", "speeds", *RANGE_FIELDS]
                )
            elif self.kind_slug == "backgrounds":
                changed = self.apply_prompts(option)
                if changed:
                    option.save(update_fields=changed)
            return option
