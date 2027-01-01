from django import forms
from django.template.loader import render_to_string
from django.utils.safestring import mark_safe

from accounts.models import Membership
from character_build import ability_scores
from character_build.ability_methods import BASE_LABELS, METHOD_LABELS, POINT_RANGE, ability_keys
from character_build.ability_scores import rules_for
from character_build.forms_abilities import AssignForm
from character_options import movement
from character_options.background_notes import no_rules_label, no_rules_notes
from character_options.background_prompts import GENERAL_PROMPTS, prompts_for
from character_options.editions import club_edition, edition_q
from character_options.models import Background, CharacterClass, Species
from character_options.services import match_option

from . import new_abilities, portraits
from .appearance import appearance_guide, outside_note
from .classes import check_edit, class_summary
from .models import (
    ABILITIES,
    ABILITY_GROUPS,
    ALIGNMENT_CHOICES,
    OTHER,
    PERSONALITY_FIELDS,
    PRONOUNS_CHOICES,
    Character,
)
from .sheet import DASH, ability_modifier, format_modifier
from .xp_levels import MAX_LEVEL, base_xp

ABILITY_HELP = "Whole number from 1 to 30. Leave blank until you choose."
ABILITY_HELP_ID = "ability-help"
ABILITY_INPUT_HELP = "Final scores, with every bonus. Or use the Ability scores page."


class _OwnerChoice(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        return obj.user.display_name


def _club_members(club):
    return (
        Membership.objects.current()
        .filter(club=club)
        .select_related("user")
        .order_by("user__display_name")
    )


# A leading blank option means "not set". Without it, a blank saved value
# preselects the first option and saving silently stores that option.
BLANK_CHOICE = ("", "\u2014")


def _dropdown(choices):
    return [BLANK_CHOICE, *choices]


# Dropdown choices: blank, the officially published options, alphabetized, then
# "Other". "Other" is appended last so the official options stay alphabetized.
def _dropdown_with_other(choices):
    return [*_dropdown(choices), (OTHER, OTHER)]


def _option_records(model, club, current_value, edition):
    qs = model.objects.for_club(club).filter(is_active=True)
    if edition:
        qs = qs.filter(edition_q(edition))
    if current_value:
        # Include the current record even if archived, for edit preselection.
        qs = qs | model.objects.for_club(club).filter(name__iexact=current_value)
    return qs.order_by("sort_order", "name").distinct()


def _option_choices(model, club, current_value=None, edition=None, unruled=None, club_admin=False):
    """Build choices for a club-scoped option field.

    Includes active records, plus the current record even if archived.
    Returns a list of (value, label) tuples where value is the record name.
    """
    qs = _option_records(model, club, current_value, edition)
    if unruled is None:
        unruled = no_rules_notes(club, edition, club_admin) if model is Background else {}
    return _option_labels(qs, unruled, club_admin)


def _option_labels(records, unruled, club_admin=False):
    """Return (name, label) choices; rows with no rules data come last, each group in order."""
    choices = []
    last = []
    for obj in records:
        label = obj.name
        target = choices
        if obj.name in unruled:
            label = f"{obj.name} {no_rules_label(club_admin)}"
            target = last
        if not obj.is_active:
            label = f"{obj.name} (archived)"
        target.append((obj.name, label))
    return choices + last


class PortraitSelect(forms.RadioSelect):
    """Radio grid of silhouettes; each tile draws its silhouette in the chosen colour."""

    template_name = "player_characters/widgets/portrait_radios.html"
    option_template_name = "player_characters/widgets/portrait_option.html"
    color = portraits.DEFAULT_COLOR
    character_name = ""

    active_set = None
    saved = None

    def format_value(self, value):
        return super().format_value(portraits.canonical(value))

    def get_context(self, name, value, attrs):
        context = super().get_context(name, value, attrs)
        context["widget"].update(
            active_set=self.active_set,
            saved_key=self.saved.key if self.saved else "",
            saved_set=portraits.set_key_for_name(self.saved.species) if self.saved else "",
        )
        return context

    def _render(self, template_name, context, renderer=None):
        # The form renderer cannot find project templates, and the tiles include
        # components/portrait.html. Render with the project template engine.
        return mark_safe(render_to_string(template_name, context))

    def create_option(self, name, value, *args, **kwargs):
        option = super().create_option(name, value, *args, **kwargs)
        option["preview"] = {
            "portrait": value,
            "portrait_color": self.color,
            "name": self.character_name,
        }
        return option


def portrait_choices(active_set, saved):
    groups = [(None, [("", "No portrait")])]
    if saved:
        current = [(saved.key, saved.label)] if saved not in portraits.in_set(active_set) else []
        groups.append(("current", current))
    for set_key, _ in portraits.SPECIES_SETS:
        groups.append(
            (
                set_key,
                [
                    (entry.key, entry.label)
                    for entry in portraits.in_set(set_key)
                    if entry != saved or set_key == active_set
                ],
            )
        )
    return groups


HAND_NUMBERS = ("armor_class", "max_hp", "carrying_capacity_lb")


class AboutTextWidget(forms.Textarea):
    def __init__(self, count_from=3600, rows=4):
        super().__init__(attrs={"rows": rows, "data-wm-count-from": count_from})

    def value_from_datadict(self, data, files, name):
        # Browsers count a line break once but submit it as CRLF.
        value = super().value_from_datadict(data, files, name)
        return value.replace("\r\n", "\n") if value else value


WEIGHT_WIDGET = forms.NumberInput(attrs={"min": 1, "max": 5000, "inputmode": "numeric"})
HEIGHT_ERROR = "Enter a height from 1 inch to 30 feet."
MAX_HEIGHT_IN = 360


class AppearanceFields(forms.Form):
    """Height as feet and inches. The total is stored on ``instance.height_in``."""

    height_feet = forms.IntegerField(
        label="Feet",
        required=False,
        widget=forms.NumberInput(attrs={"min": 0, "max": 30, "inputmode": "numeric"}),
    )
    height_inches = forms.IntegerField(
        label="Inches",
        required=False,
        widget=forms.NumberInput(attrs={"min": 0, "max": 11, "inputmode": "numeric"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "species" not in self.fields:
            species = self.instance.species_option
            self.appearance_guides = {"": appearance_guide(species)} if species else {}
        total = getattr(self.instance, "height_in", None)
        if total:
            self.initial.setdefault("height_feet", total // 12)
            self.initial.setdefault("height_inches", total % 12)

    def personality_fields(self):
        editing = "background" in self.fields
        if editing:
            prompts = self.prompt_map.get(self["background"].value(), GENERAL_PROMPTS)
        else:
            prompts = prompts_for(self.instance.background_option)
        for name in PERSONALITY_FIELDS:
            field = self[name]
            yield field, prompts[name], not editing and not field.value()

    def appearance_guide(self):
        key = self["species"].value() if "species" in self.fields else ""
        return self.appearance_guides.get(key)

    def appearance_note(self):
        return outside_note(
            self.appearance_guide(), self.instance.height_in, self.instance.weight_lb
        )

    def clean(self):
        cleaned = super().clean()
        if "height_feet" not in self.fields or self.errors.keys() & {
            "height_feet",
            "height_inches",
        }:
            return cleaned
        feet = cleaned.get("height_feet")
        inches = cleaned.get("height_inches")
        if feet is None and inches is None:
            self.instance.height_in = None
            return cleaned
        if feet is None:
            self.add_error("height_feet", "Enter the feet. Use 0 for a character under 1 foot.")
            return cleaned
        inches = inches or 0
        total = feet * 12 + inches
        if min(feet, inches) < 0 or inches > 11 or not 1 <= total <= MAX_HEIGHT_IN:
            self.add_error("height_feet", HEIGHT_ERROR)
        else:
            self.instance.height_in = total
        return cleaned


def other_text(form, cleaned, field, label):
    """Return the text typed for "Other", or add an error on the text box when it is empty."""
    text = (cleaned.get(f"{field}_freetext") or "").strip()
    if not text:
        form.add_error(f"{field}_freetext", f"Enter the {label}, or pick the blank option.")
    return text


class CharacterForm(AppearanceFields, forms.ModelForm):
    # A Select widget with the club's active options, but a plain
    # CharField: any value stays valid (the model is an unrestricted CharField),
    # and "Other" plus freetext is the supported escape hatch for custom values.
    char_class = forms.CharField(
        label="Class",
        required=False,
        widget=forms.Select(),
    )
    species = forms.CharField(
        label="Species",
        required=False,
        widget=forms.Select(),
    )
    background = forms.CharField(
        label="Background",
        required=False,
        widget=forms.Select(),
    )
    pronouns = forms.CharField(
        label="Pronouns",
        required=False,
        widget=forms.Select(choices=_dropdown_with_other(PRONOUNS_CHOICES)),
    )
    alignment = forms.CharField(
        label="Alignment",
        required=False,
        widget=forms.Select(choices=_dropdown(ALIGNMENT_CHOICES)),
    )
    # Freetext inputs revealed when "Other" is chosen. Not model fields: they
    # feed back into the matching dropdown field via clean().
    char_class_freetext = forms.CharField(label="Class (other)", required=False, max_length=60)
    species_freetext = forms.CharField(label="Species (other)", required=False, max_length=60)
    background_freetext = forms.CharField(label="Background (other)", required=False, max_length=60)
    pronouns_freetext = forms.CharField(label="Pronouns (other)", required=False, max_length=60)

    class Meta:
        model = Character
        fields = [
            "name",
            "level",
            "char_class",
            "species",
            "size",
            "background",
            "pronouns",
            "alignment",
            *[a[0] for a in ABILITIES],
            "armor_class",
            "max_hp",
            "description",
            "weight_lb",
            "physical_description",
            *PERSONALITY_FIELDS,
            "carrying_capacity_lb",
            "portrait",
            "portrait_color",
        ]
        labels = {"description": "Additional details"}
        help_texts = {
            "level": f"Optional. Whole number from 1 to {MAX_LEVEL}.",
            "size": "Pick one when your species allows more than one size.",
            "description": (
                "History, goals or other notes about your character. "
                "Put looks in Physical description."
            ),
        }
        widgets = {
            "size": forms.Select(choices=(("", "Pick a size"), *movement.SIZES)),
            "portrait": PortraitSelect,
            "portrait_color": forms.RadioSelect,
            "level": forms.NumberInput(attrs={"min": 1}),
            **{a[0]: forms.NumberInput(attrs={"min": 1, "max": 30}) for a in ABILITIES},
            "armor_class": forms.NumberInput(attrs={"min": 0, "max": 40}),
            "max_hp": forms.NumberInput(attrs={"min": 1}),
            "weight_lb": WEIGHT_WIDGET,
            "physical_description": AboutTextWidget,
            **{name: AboutTextWidget(count_from=1800, rows=3) for name in PERSONALITY_FIELDS},
            "description": forms.Textarea(attrs={"rows": 6}),
            "carrying_capacity_lb": forms.NumberInput(attrs={"min": 1}),
        }

    def clean_portrait_color(self):
        return (
            self.cleaned_data.get("portrait_color")
            or self.instance.portrait_color
            or portraits.DEFAULT_COLOR
        )

    @property
    def ability_groups(self):
        """The six ability fields grouped into Physical then Mental, in ABILITIES order.

        Used by the form template to render one fieldset per group; tab order stays
        strength, dexterity, constitution, intelligence, wisdom, charisma.
        """
        groups = []
        for group_name, fields in ABILITY_GROUPS:
            groups.append((group_name, [self[field] for field in fields]))
        return groups

    @property
    def ability_input_help(self):
        return ABILITY_INPUT_HELP

    @property
    def ability_method_label(self):
        return BASE_LABELS.get(self.instance.ability_method, BASE_LABELS[""])

    @property
    def ability_base_groups(self):
        """The saved base scores as (group, [(label, text)]) for the read-only view."""
        labels = {name: label for name, _, label in ABILITIES}
        groups = []
        for group_name, names in ABILITY_GROUPS:
            rows = []
            for name in names:
                score = getattr(self.instance, name)
                if score is None:
                    text = DASH
                else:
                    text = f"{score} ({format_modifier(ability_modifier(score))})"
                rows.append((labels[name], text))
            groups.append((group_name, rows))
        return groups

    @property
    def ability_help_id(self):
        return ABILITY_HELP_ID

    @property
    def ability_help(self):
        return ABILITY_HELP

    def __init__(
        self,
        *args,
        club,
        choose_owner=False,
        ability_rules=None,
        staff=False,
        membership=None,
        ability_data=None,
        club_admin=False,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.club = club
        self._saved_level = self.instance.level if self.instance.pk else None
        if "level" in self.fields and not (self._saved_level or 0) > MAX_LEVEL:
            self.fields["level"].widget.attrs["max"] = MAX_LEVEL
        self.ability_inputs = False
        self.new_abilities = False
        self.assign_form = None
        self.open_roll = None
        rules = ability_rules or rules_for(club)
        self.hand_numbers = True
        if not self.instance.pk:
            self.fields.pop("size", None)
            self.hand_numbers = staff or rules.free_on
            for name in HAND_NUMBERS:
                if name not in self.fields:
                    continue
                if self.hand_numbers:
                    self.fields[name].help_text = "Leave blank to work it out."
                else:
                    del self.fields[name]
        if "strength" in self.fields and not self.instance.pk:
            for name, _, _ in ABILITIES:
                del self.fields[name]
            if membership is not None:
                self._setup_new_abilities(membership, rules, ability_data)
        elif "strength" in self.fields:
            keep = not self.instance.ability_method and (rules.free_on or staff)
            self.ability_inputs = keep
            if not keep:
                for name, _, _ in ABILITIES:
                    del self.fields[name]
        self.choose_owner = choose_owner
        if choose_owner:
            self.fields["owner"] = _OwnerChoice(queryset=_club_members(club))
            self.order_fields(["owner", *self.Meta.fields])

        edition = self.instance.rules_edition or club_edition(club)
        # Build dropdown choices from club records.
        # Pass current value to include archived record if the character uses it.
        self.fields["char_class"].widget.choices = _dropdown_with_other(
            _option_choices(CharacterClass, club, self.instance.char_class, edition)
        )
        species = _option_records(Species, club, self.instance.species, edition)
        self.fields["species"].widget.choices = _dropdown_with_other(_option_labels(species, {}))
        self.appearance_guides = {
            obj.name: guide for obj in species if (guide := appearance_guide(obj))
        }
        self._setup_size(species)
        unruled = no_rules_notes(club, edition, club_admin)
        backgrounds = _option_records(Background, club, self.instance.background, edition)
        self.fields["background"].widget.choices = _dropdown_with_other(
            _option_labels(backgrounds, unruled, club_admin)
        )
        self.prompt_map = {"": GENERAL_PROMPTS, **{bg.name: prompts_for(bg) for bg in backgrounds}}
        self.background_summaries = {"id_background": unruled} if unruled else {}

        if self.instance.pk and self.instance.added_classes.exists():
            self.fields["level"].label = "Total level"
            self.fields[
                "level"
            ].help_text = f"{class_summary(self.instance)}. Change the split on the Classes page."

        # The record as saved, before the dropdowns are matched below. The edit
        # page shows these as the "Current" values.
        # Set ability help text and aria-describedby for each ability field.
        for ability_name, _, _ in ABILITIES:
            if ability_name not in self.fields:
                continue
            self.fields[ability_name].help_text = ""
            self.fields[ability_name].widget.attrs["aria-describedby"] = ABILITY_HELP_ID

        if "portrait" in self.fields:
            self.initial["portrait"] = portraits.canonical(self.initial.get("portrait"))

        self._setup_starting_level(club)

        self.saved_values = dict(self.initial)
        self._match_saved_dropdowns()
        if "portrait" in self.fields:
            self._setup_portraits()

        # Compute custom flags before is_valid() mutates the instance.
        # A field is "custom" when the FK is null and the text is non-empty.
        self.custom_fields = set()
        for field_name, fk_name in [
            ("char_class", "class_option"),
            ("species", "species_option"),
            ("background", "background_option"),
        ]:
            fk_val = getattr(self.instance, fk_name + "_id", None)
            text_val = getattr(self.instance, field_name, "")
            if fk_val is None and text_val:
                self.custom_fields.add(field_name)

    def _setup_new_abilities(self, membership, rules, ability_data):
        """On create, add the method chooser and the assign form for the chosen method."""
        self.new_abilities = True
        self.rules = rules
        self.methods = ability_scores.methods_for_new(membership)
        self.open_roll = ability_scores.open_new_roll(membership)
        self.fields["ability_method"] = forms.ChoiceField(
            label="How do you get your scores?",
            required=False,
            choices=[("", "Later"), *[(m, METHOD_LABELS[m]) for m in self.methods]],
            widget=forms.RadioSelect,
        )
        if "free" in self.methods:
            self.fields["final_scores"] = forms.BooleanField(
                required=False,
                label="These scores already have every bonus (an existing character)",
            )
        source = (
            ability_data if ability_data is not None else (self.data if self.is_bound else None)
        )
        self.ability_source = source
        raw = (source.get("ability_method") if source is not None else None) or self.initial.get(
            "ability_method", ""
        )
        self.chosen_method = raw if raw in self.methods else ""
        if not self.chosen_method:
            return
        if self.chosen_method == "point_buy" and source is not None:
            # Point buy starts every score at the minimum, so the boxes show it.
            source = source.copy()
            for key in ability_keys():
                if not (source.get(key) or "").strip():
                    source[key] = str(POINT_RANGE[0])
            self.ability_source = source
        self.assign_form = AssignForm(
            source,
            method=self.chosen_method,
            numbers=self.open_roll.totals if self.open_roll else None,
            rules=rules,
        )

    @property
    def ability_panel(self):
        """The live panel for the chosen method, or None."""
        if not self.new_abilities or not self.chosen_method:
            return None
        source = self.ability_source if self.ability_source is not None else {}
        record = match_option(self.club, CharacterClass, self.class_text())
        return new_abilities.panel(
            self.chosen_method,
            source,
            rules=self.rules,
            roll=self.open_roll,
            hit_die=record.hit_die if record else None,
        )

    def class_text(self):
        if self.is_bound:
            return (self.data.get(self.add_prefix("char_class")) or "").strip()
        return (self.initial.get("char_class") or "").strip()

    def ability_choice(self):
        """Return (method, scores, final) for a valid form. Method is "" for Later."""
        method = self.cleaned_data.get("ability_method", "")
        scores = self.assign_form.scores() if method and self.assign_form else {}
        return method, scores, bool(self.cleaned_data.get("final_scores"))

    def _clean_new_abilities(self):
        method = self.cleaned_data.get("ability_method", "")
        if "ability_method" in self.errors:
            return
        if not method:
            if any(self.data.get(key) not in (None, "") for key in ability_keys()):
                self.add_error(None, "Choose a method for your scores, or leave them blank.")
            return
        if method == "roll" and self.open_roll is None:
            self.add_error("ability_method", "Roll your scores first.")
            return
        if self.assign_form is not None and not self.assign_form.is_valid():
            for message in self.assign_form.non_field_errors():
                self.add_error(None, message)
            for key in ability_keys():
                for message in self.assign_form.errors.get(key, []):
                    self.add_error(None, f"{new_abilities.LABELS[key]}: {message}")

    def _setup_size(self, species):
        """Offer only the sizes the chosen species allows."""
        labels = dict(movement.SIZES)
        self.size_options = {
            obj.name: [[key, labels[key]] for key in labels if key in (obj.sizes or [])]
            for obj in species
            if obj.sizes
        }
        self.size_state = "hidden"
        self.size_label = ""
        if "size" not in self.fields:
            return
        chosen = self.data.get("species") if self.is_bound else self.instance.species
        options = self.size_options.get(chosen or "", [])
        self.fields["size"].widget.choices = [("", "Pick a size"), *options]
        if len(options) == 1:
            self.size_state = "one"
            self.size_label = options[0][1]
        elif options:
            self.size_state = "choice"

    def _portrait_set(self, species):
        return self.portrait_sets.get(species.strip().lower())

    def _setup_portraits(self):
        # Archived options can still be used by existing characters.
        self.portrait_sets = {label.lower(): key for key, label in portraits.SPECIES_SETS}
        self.portrait_sets.update(
            (row.name.lower(), row.portrait_set_key) for row in Species.objects.for_club(self.club)
        )
        self.saved_portrait = (
            portraits.canonical(self.instance.portrait) if self.instance.pk else ""
        )
        species = self["species"].value()
        if species == OTHER:
            species = self["species_freetext"].value()
        widget = self.fields["portrait"].widget
        widget.active_set = self._portrait_set(species or "")
        widget.saved = portraits.silhouette(self.saved_portrait)
        widget.choices = portrait_choices(widget.active_set, widget.saved)
        widget.color = self.instance.portrait_color or portraits.DEFAULT_COLOR
        widget.character_name = self["name"].value() or ""
        self.fields["portrait_color"].required = False

    def _clean_portrait(self, cleaned_data):
        value = cleaned_data["portrait"]
        if not value and self.add_prefix("portrait") not in self.data:
            cleaned_data["portrait"] = self.saved_portrait
            return
        key = portraits.canonical(value)
        species = cleaned_data["species"]
        allowed = portraits.in_set(self._portrait_set(species))
        if value and (
            not key or (key != self.saved_portrait and portraits.silhouette(key) not in allowed)
        ):
            self.add_error(
                "portrait",
                forms.ValidationError(
                    "Pick a portrait for %(species)s, or No portrait."
                    if species
                    else "Choose a species for this portrait, or pick No portrait.",
                    code="invalid_choice",
                    params={"species": species},
                ),
            )
            return
        cleaned_data["portrait"] = key

    def _match_saved_dropdowns(self):
        """Preselect the right option for a saved value that is not an exact choice.

        Without this, a select whose value matches no option shows its first
        option, and saving the form silently overwrites the saved value.
        """
        for field in ("char_class", "species", "background", "pronouns", "alignment"):
            saved = (self.initial.get(field) or "").strip()
            if not saved:
                continue
            choices = self.fields[field].widget.choices
            match = next(
                (
                    value
                    for value, _label in choices
                    if value and value.casefold() == saved.casefold()
                ),
                None,
            )
            if match is not None:
                self.initial[field] = match
            elif field == "alignment":
                # Alignment has no "Other": keep the saved value as its own option.
                self.fields[field].widget.choices = [*choices, (saved, saved)]
            else:
                self.initial[field] = OTHER
                self.initial[f"{field}_freetext"] = saved

    def clean(self):
        cleaned_data = super().clean()
        # Resolve the three option fields into FK records.
        self._options = {}
        for field_name, model in [
            ("char_class", CharacterClass),
            ("species", Species),
            ("background", Background),
        ]:
            value = cleaned_data.get(field_name, "").strip()
            if value == OTHER:
                # "Other" -> freetext, no FK.
                label = "class" if field_name == "char_class" else field_name
                cleaned_data[field_name] = other_text(self, cleaned_data, field_name, label)
                self._options[field_name] = None
            elif value == "":
                # Blank -> no FK, empty text.
                cleaned_data[field_name] = ""
                self._options[field_name] = None
            else:
                # Listed value -> look up in club (includes archived for current record).
                record = match_option(self.club, model, value)
                if record:
                    # Matched a record: use its canonical name and set FK.
                    cleaned_data[field_name] = record.name
                    self._options[field_name] = record
                else:
                    # No match (legacy POSTs, unseeded test clubs): keep as custom text, no FK.
                    self._options[field_name] = None

        if "size" in cleaned_data:
            species = self._options["species"]
            sizes = species.sizes if species else []
            if len(sizes) < 2:
                cleaned_data["size"] = ""
            elif cleaned_data["size"] and cleaned_data["size"] not in sizes:
                self.add_error("size", "Pick a size your species allows.")

        if "portrait" in cleaned_data:
            self._clean_portrait(cleaned_data)

        # Pronouns: handle "Other" -> freetext (no FK for pronouns).
        if cleaned_data.get("pronouns") == OTHER:
            cleaned_data["pronouns"] = other_text(self, cleaned_data, "pronouns", "pronouns")

        if self.new_abilities:
            self._clean_new_abilities()
        if self.instance.pk and "level" not in self.errors:
            self._check_class_levels(cleaned_data)
        return cleaned_data

    def _setup_starting_level(self, club):
        """On create, default Level to the club level and show or lock it."""
        self._required_level = None
        if self.instance.pk or "level" not in self.fields:
            return
        level = club.starting_level
        field = self.fields["level"]
        field.initial = level
        self.initial.setdefault("level", level)
        if club.require_starting_level:
            self._required_level = level
            field.help_text = f"This club requires level {level} for new characters."
            field.widget.attrs["readonly"] = True
        else:
            field.help_text = f"This club suggests level {level}."

    def clean_level(self):
        level = self.cleaned_data.get("level")
        required = self._required_level
        if required is not None and level != required:
            # Put the club level back in the re-rendered read-only field.
            self.data = self.data.copy()
            self.data[self.add_prefix("level")] = required
            raise forms.ValidationError(f"This club requires level {required} for new characters.")
        if level is not None and level > MAX_LEVEL and level != self._saved_level:
            raise forms.ValidationError(f"Enter a level from 1 to {MAX_LEVEL}.")
        return level

    def _check_class_levels(self, cleaned_data):
        """Refuse an edit that breaks the levels of added classes."""
        level = cleaned_data.get("level")
        first = self._options.get("char_class")
        name = cleaned_data.get("char_class", "")
        clash = (
            first is not None and self.instance.added_classes.filter(character_class=first).exists()
        )
        for message in check_edit(self.instance, level, first, name):
            if level is None:
                field = "level"
            elif first is None and not name:
                field = "char_class"
            elif clash and message.startswith("That class"):
                field = "char_class"
            else:
                field = "level"
            self.add_error(field, message)

    def save(self, commit=True):
        # Assign the FKs on the instance before saving.
        for field_name, fk_name in [
            ("char_class", "class_option"),
            ("species", "species_option"),
            ("background", "background_option"),
        ]:
            record = self._options.get(field_name)
            setattr(self.instance, fk_name, record)

        self.instance.club = self.club
        if self.choose_owner:
            self.instance.owner = self.cleaned_data["owner"]
        if not self.instance.pk:
            self.instance.xp = base_xp(self.instance.level)
        if commit and self.instance.pk:
            # XP has its own save path. An edit must not overwrite a concurrent adjustment.
            character = super().save(commit=False)
            character.save(
                update_fields=[
                    field.name
                    for field in character._meta.concrete_fields
                    if not field.primary_key and field.name != "xp"
                ]
            )
            self._save_m2m()
            return character
        return super().save(commit=commit)


class HandoverForm(forms.Form):
    owner = _OwnerChoice(queryset=Membership.objects.none(), label="New owner")

    def __init__(self, *args, character, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["owner"].queryset = _club_members(character.club).exclude(pk=character.owner_id)
