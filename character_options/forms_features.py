"""Forms for club features and their options."""

from types import SimpleNamespace

from django import forms
from django.db.models import Max

from character_options import rules, spell_slots
from character_options.editions import BOTH
from character_options.forms import edition_field
from character_options.forms_content import TEXT_ERRORS, TEXT_HELP, TEXT_LABELS, text_widgets
from character_options.forms_effects import EffectFormSet, apply_hint_action
from character_options.models import CharacterClass, FeatureOption, OptionFeature, Subclass
from character_options.srd_edits import note_srd_edit
from items.weapons import WEAPON_CATEGORIES
from player_characters.models import ABILITIES

SOURCE_FIELDS = {
    "Species": "species",
    "CharacterClass": "character_class",
    "Subclass": "subclass",
    "Background": "background",
}


def source_field(source):
    """Return the OptionFeature FK field name for a source object."""
    return SOURCE_FIELDS[type(source).__name__]


def features_of(club, source):
    """Return the club-scoped features of one source."""
    return OptionFeature.objects.for_club(club).filter(**{source_field(source): source})


def format_level_table(table):
    """Return a level table as text: a header line, then one line per level."""
    if not table:
        return ""
    lines = ["Level | " + " | ".join(table["columns"])]
    for row in table["rows"]:
        lines.append(" | ".join([str(row["level"]), *row["values"]]))
    return "\n".join(lines)


def _table_error(table):
    return rules.feature_field_errors({"level_table": table}).get("level_table")


def parse_level_table(text):
    """Parse level table text into the stored JSON shape.

    Args:
        text: A header line ``Level | Col A | Col B``, then lines ``3 | 4d6 | d6``.

    Returns:
        dict: ``{"columns": [...], "rows": [{"level": int, "values": [...]}]}``,
        or ``{}`` for blank text.

    Raises:
        forms.ValidationError: The message starts with ``Line N:``.
    """
    columns = None
    header_line = 1
    rows = []
    for number, line in enumerate((text or "").splitlines(), start=1):
        if not line.strip():
            continue
        cells = [cell.strip() for cell in line.split("|")]
        if columns is None:
            if cells[0].lower() != "level":
                raise forms.ValidationError(
                    f"Line {number}: Start the first line with Level, then the column names."
                )
            columns = cells[1:]
            header_line = number
            problem = _table_error(
                {"columns": columns, "rows": [{"level": 1, "values": [""] * len(columns)}]}
            )
            if problem:
                raise forms.ValidationError(f"Line {number}: {problem}")
            continue
        if len(rows) >= rules.TABLE_ROWS_MAX:
            raise forms.ValidationError(
                f"Line {number}: A level table has 1 to {rules.TABLE_ROWS_MAX} rows."
            )
        if len(cells) != len(columns) + 1:
            raise forms.ValidationError(
                f"Line {number}: Expected {len(columns) + 1} cells (a level and "
                f"{len(columns)} values), found {len(cells)}."
            )
        if not (cells[0].isascii() and cells[0].isdigit()):
            raise forms.ValidationError(f"Line {number}: The level must be a whole number.")
        rows.append({"level": int(cells[0]), "values": cells[1:]})
        problem = _table_error({"columns": columns, "rows": rows})
        if problem:
            raise forms.ValidationError(f"Line {number}: {problem}")
    if columns is None:
        return {}
    if not rows:
        raise forms.ValidationError(f"Line {header_line}: Add one line per level under the header.")
    return {"columns": columns, "rows": rows}


FILL_TABLE_FIELD = "fill_table"


def form_with_starter(data, *, club, source, instance):
    """Return an unbound form that holds the posted values and the third-caster starter.

    Nothing saves and no error shows. The admin edits the rows, then presses Save.
    """
    bound = FeatureForm(data, club=club, source=source, instance=instance)
    initial = {name: bound[name].data for name in bound.fields}
    initial["level_table"] = format_level_table(spell_slots.third_caster_table())
    form = FeatureForm(club=club, source=source, instance=instance, initial=initial)
    if bound.effects_formset.posted:
        form.effects_formset = bound.effects_formset.as_unbound()
    return form


def form_with_hint_action(data, *, club, source, instance):
    """Return an unbound form after Add this effect or Dismiss on a hint."""
    return FeatureForm(data, club=club, source=source, instance=instance).with_hint_action(data)


USES_FIELDS = (
    "state_name",
    "uses_kind",
    "uses_count",
    "uses_ability",
    "recharge",
    "recharge_dice",
    "restore_kind",
    "restore_min_level",
    "restore_resource",
    "restore_amount",
    "resource",
)


# Which Uses fields show for which kind: "field:value" or "field:*" for any non-empty value.
USES_SHOW_FOR = {
    "uses_count": "uses_kind:fixed",
    "uses_ability": "uses_kind:ability",
    "restore_kind": "uses_kind:*",
    "resource": "uses_kind:*",
    "recharge_dice": "recharge:long_dice",
    "restore_min_level": "restore_kind:spell_slot",
    "restore_resource": "restore_kind:resource",
    "restore_amount": "restore_kind:resource",
}


class FeatureForm(forms.Form):
    """Add or edit one feature of a source."""

    name = forms.CharField(
        max_length=rules.FEATURE_NAME_MAX,
        strip=False,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    level = forms.IntegerField(
        initial=1, widget=forms.NumberInput(attrs={"class": "form-control", "inputmode": "numeric"})
    )
    description = forms.CharField(
        required=False,
        max_length=rules.DESCRIPTION_MAX,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 5}),
    )
    edition = edition_field()
    grants_skills = forms.MultipleChoiceField(
        required=False,
        label="Granted skills",
        choices=[(key, label) for key, label, _ability in rules.SKILLS],
        widget=forms.CheckboxSelectMultiple(attrs={"class": "row row-cols-2 row-cols-md-3 g-1"}),
    )
    grants_saves = forms.MultipleChoiceField(
        required=False,
        label="Granted saving throws",
        choices=rules.SAVES,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "row row-cols-2 row-cols-md-3 g-1"}),
    )
    grants_tools = forms.MultipleChoiceField(
        required=False,
        label="Granted tools",
        choices=rules.TOOLS,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "row row-cols-1 row-cols-md-3 g-1"}),
    )
    choice_kind = forms.ChoiceField(
        required=False,
        label="Choice kind",
        choices=rules.CHOICE_KINDS,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    choice_count = forms.IntegerField(
        required=False,
        initial=0,
        label="Choice count",
        widget=forms.NumberInput(attrs={"class": "form-control", "inputmode": "numeric"}),
    )
    choice_count_kind = forms.ChoiceField(
        required=False,
        choices=rules.CHOICE_COUNT_KINDS,
        initial="fixed",
        label="Pick count from",
        help_text=(
            "Level table reads the first column of the level table at the character's class level."
        ),
        widget=forms.Select(
            attrs={"class": "form-select", "aria-describedby": "id_choice_count_kind_help"}
        ),
    )
    choice_timing = forms.ChoiceField(
        required=False,
        label="Choice timing",
        choices=rules.CHOICE_TIMINGS,
        initial="build",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    choice_from_skills = forms.MultipleChoiceField(
        required=False,
        label="Choose from these skills",
        choices=[(key, label) for key, label, _ability in rules.SKILLS],
        widget=forms.CheckboxSelectMultiple(attrs={"class": "row row-cols-2 row-cols-md-3 g-1"}),
    )
    choice_from_tools = forms.MultipleChoiceField(
        required=False,
        label="Choose from these tools",
        choices=rules.TOOLS,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "row row-cols-1 row-cols-md-3 g-1"}),
    )
    choice_from_feats = forms.MultipleChoiceField(
        required=False,
        label="Choose from these feat categories",
        choices=rules.FEAT_CATEGORIES,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "row row-cols-2 row-cols-md-3 g-1"}),
    )

    choice_from_weapons = forms.MultipleChoiceField(
        required=False,
        choices=WEAPON_CATEGORIES,
        label="Choose from these weapon categories",
        help_text="Leave empty for all Simple and Martial weapons with a mastery.",
        widget=forms.CheckboxSelectMultiple(attrs={"class": "row row-cols-1 row-cols-md-3 g-1"}),
    )

    class_role = forms.ChoiceField(
        required=False,
        label="Class role",
        choices=rules.CLASS_ROLES,
        initial="any",
        help_text=(
            "First class only: for example saving throws. "
            "Added class only: what a class gives when you multiclass into it."
        ),
        widget=forms.Select(
            attrs={"class": "form-select", "aria-describedby": "id_class_role_help"}
        ),
    )

    state_name = forms.CharField(
        required=False,
        max_length=rules.STATE_NAME_MAX,
        label="State name",
        help_text=(
            "Optional. A state the feature switches on, such as Shifted, Withdrawn or Revealed. "
            "Option effects can apply only while it is on."
        ),
        widget=forms.TextInput(
            attrs={"class": "form-control", "aria-describedby": "id_state_name_help"}
        ),
    )
    uses_kind = forms.ChoiceField(
        required=False,
        label="Uses",
        choices=rules.USES_KINDS,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    uses_count = forms.IntegerField(
        required=False,
        initial=0,
        label="Number of uses",
        help_text=f"Only for a fixed number: 1 to {rules.USES_MAX}.",
        widget=forms.NumberInput(
            attrs={
                "class": "form-control",
                "inputmode": "numeric",
                "aria-describedby": "id_uses_count_help",
            }
        ),
    )
    uses_ability = forms.ChoiceField(
        required=False,
        label="Uses ability",
        choices=[("", "No ability")] + [(key, label) for key, _short, label in ABILITIES],
        help_text="Only for an ability modifier. The sheet shows at least 1.",
        widget=forms.Select(
            attrs={"class": "form-select", "aria-describedby": "id_uses_ability_help"}
        ),
    )
    recharge = forms.ChoiceField(
        required=False,
        label="Recharge",
        choices=rules.RECHARGES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    recharge_dice = forms.CharField(
        required=False,
        max_length=rules.RECHARGE_DICE_MAX,
        label="Recharge dice",
        help_text="Only for After a number of long rests: dice such as 1d4.",
        widget=forms.TextInput(
            attrs={"class": "form-control", "aria-describedby": "id_recharge_dice_help"}
        ),
    )
    restore_kind = forms.ChoiceField(
        required=False,
        label="Restore by spending",
        choices=rules.RESTORE_KINDS,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    restore_min_level = forms.IntegerField(
        required=False,
        label="Minimum slot level",
        help_text="Only for a spell slot: the lowest slot level, 1 to 9.",
        widget=forms.NumberInput(
            attrs={"class": "form-control", "aria-describedby": "id_restore_min_level_help"}
        ),
    )
    restore_resource = forms.ChoiceField(
        required=False,
        label="Pool to spend",
        choices=rules.RESOURCES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    restore_amount = forms.IntegerField(
        required=False,
        min_value=1,
        max_value=rules.TABLE_USES_MAX,
        label="Amount to spend",
        help_text=f"Only for a class pool: 1 to {rules.TABLE_USES_MAX}.",
        widget=forms.NumberInput(
            attrs={"class": "form-control", "aria-describedby": "id_restore_amount_help"}
        ),
    )
    resource = forms.ChoiceField(
        required=False,
        label="Class pool",
        help_text="Names a class pool, such as Rage or Sorcery Points. It needs uses.",
        choices=rules.RESOURCES,
        widget=forms.Select(attrs={"class": "form-select", "aria-describedby": "id_resource_help"}),
    )
    level_table = forms.CharField(
        required=False,
        strip=False,
        max_length=10000,
        label="Table by level",
        help_text=(
            "First line: Level | Energy dice. Then one line per level: 3 | 4d6. "
            "Leave blank for no table."
        ),
        widget=forms.Textarea(
            attrs={
                "class": "form-control font-monospace",
                "rows": 6,
                "aria-describedby": "id_level_table_help",
            }
        ),
    )

    def __init__(self, *args, club, source, instance=None, **kwargs):
        if instance is not None and not args:
            kwargs.setdefault("initial", self._initial_from(instance))
        super().__init__(*args, **kwargs)
        self.club = club
        self.source = source
        self.instance = instance
        # Only a class feature shows the role; a role posted on another source meets the rule.
        self.show_class_role = isinstance(source, CharacterClass)
        self.show_slot_starter = isinstance(source, Subclass)
        self.effects_formset = EffectFormSet(
            self.data or None, effects=instance.effects if instance else [], prefix="effects"
        )
        self.effects_formset.set_hints(
            (self.data.get("description") if self.is_bound else self.initial.get("description"))
            or "",
            source_kind="feature",
            dismissed=instance.effect_hints_dismissed if instance else [],
            can_dismiss=instance is not None,
        )
        if not isinstance(source, CharacterClass):
            # Hide the subclass kind here; the field still accepts it so the rule speaks.
            self.fields["choice_kind"].widget.choices = [
                c for c in rules.CHOICE_KINDS if c[0] != "subclass"
            ]

    @staticmethod
    def _labels(choices, keys):
        """Return the labels of the chosen keys, in the order of the choices."""
        chosen = set(keys or [])
        return [label for key, label in choices if key in chosen]

    def _fold(self, names, summary_open, summary):
        """Return one fold: open when a field has an error or the section holds a value."""
        has_error = any(name in self.errors for name in names)
        return SimpleNamespace(open=has_error or bool(summary_open), summary=summary)

    def uses_fields(self):
        """Return each Uses field with the rule that shows it ("" for always)."""
        return [(self[name], USES_SHOW_FOR.get(name, "")) for name in USES_FIELDS]

    @property
    def folds(self):
        """Return the open flag and the summary line of each optional section."""
        value = {name: self[name].value() for name in self.fields}
        skills = self._labels([(k, label) for k, label, _a in rules.SKILLS], value["grants_skills"])
        saves = [f"{n} save" for n in self._labels(rules.SAVES, value["grants_saves"])]
        tools = self._labels(rules.TOOLS, value["grants_tools"])
        names = skills + saves + tools
        grants = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
        choice_kind = (
            value["choice_kind"] and dict(rules.CHOICE_KINDS).get(value["choice_kind"])
        ) or ""
        choice = choice_kind
        if choice_kind:
            if value["choice_count_kind"] == "table":
                choice += ", pick from level table"
            elif str(value["choice_count"] or "").strip() not in ("", "0"):
                choice += f", pick {value['choice_count']}"
        uses_parts = [
            (value["uses_kind"] and dict(rules.USES_KINDS).get(value["uses_kind"])) or "",
            (value["recharge"] and dict(rules.RECHARGES).get(value["recharge"])) or "",
        ]
        uses_parts = [part for part in uses_parts if part]
        if (value["state_name"] or "").strip():
            uses_parts.append(f"state {value['state_name'].strip()}")
        table_rows = [line for line in (value["level_table"] or "").splitlines() if line.strip()]
        formset = self.effects_formset
        saved = sum(1 for row in formset if getattr(row, "effect_summary", ""))
        effects_open = bool(
            saved
            or formset.hints
            or formset.notice
            or formset.non_form_errors()
            or any(row.errors for row in formset)
        )
        return SimpleNamespace(
            grants=self._fold(
                ["grants_skills", "grants_saves", "grants_tools"],
                names,
                f"Grants: {grants or 'none'}",
            ),
            choice=self._fold(
                [n for n in self.fields if n.startswith("choice_")],
                value["choice_kind"],
                f"Choice: {choice or 'none'}",
            ),
            uses=self._fold(
                list(USES_FIELDS),
                any(value[n] for n in ("uses_kind", "state_name", "recharge", "restore_kind"))
                or value["resource"],
                f"Uses: {', '.join(uses_parts) or 'none'}",
            ),
            table=self._fold(
                ["level_table"],
                table_rows,
                f"Table: {max(len(table_rows) - 1, 0)} levels" if table_rows else "Table: none",
            ),
            effects=SimpleNamespace(
                open=effects_open, summary=f"Effects: {saved} saved" if saved else "Effects: none"
            ),
        )

    def with_hint_action(self, post):
        """Return an unbound form that holds the posted values and the hint action."""
        initial = {name: self[name].data for name in self.fields}
        form = FeatureForm(
            club=self.club, source=self.source, instance=self.instance, initial=initial
        )
        form.effects_formset = apply_hint_action(self.effects_formset, post, self.instance)
        return form

    @staticmethod
    def _initial_from(feature):
        initial = {
            "name": feature.name,
            "level": feature.level,
            "description": feature.description,
            "grants_skills": feature.grants_skills,
            "grants_saves": feature.grants_saves,
            "grants_tools": feature.grants_tools,
            "choice_kind": feature.choice_kind,
            "choice_count": feature.choice_count,
            "choice_count_kind": feature.choice_count_kind,
            "choice_timing": feature.choice_timing,
            "state_name": feature.state_name,
            "class_role": feature.class_role,
            "edition": feature.edition,
            "uses_kind": feature.uses_kind,
            "uses_count": feature.uses_count,
            "uses_ability": feature.uses_ability,
            "recharge": feature.recharge,
            "recharge_dice": feature.recharge_dice,
            "restore_kind": feature.restore_with.get("kind", ""),
            "restore_min_level": feature.restore_with.get("min_level"),
            "restore_resource": feature.restore_with.get("resource", ""),
            "restore_amount": feature.restore_with.get("amount"),
            "resource": feature.resource,
            "level_table": format_level_table(feature.level_table),
        }
        if feature.choice_kind == "feat":
            initial["choice_from_feats"] = feature.choice_from
        elif feature.choice_kind == "mastery":
            initial["choice_from_weapons"] = feature.choice_from
        elif feature.choice_kind == "tool":
            initial["choice_from_tools"] = feature.choice_from
        elif feature.choice_kind == "skill_tool":
            initial["choice_from_skills"] = [
                k for k in feature.choice_from if k in rules.SKILL_KEYS
            ]
            initial["choice_from_tools"] = [k for k in feature.choice_from if k in rules.TOOL_KEYS]
        else:
            initial["choice_from_skills"] = feature.choice_from
        return initial

    def _choice_from(self, kind):
        data = self.cleaned_data
        if kind in ("skill", "expertise"):
            return list(data.get("choice_from_skills") or [])
        if kind == "feat":
            return list(data.get("choice_from_feats") or [])
        if kind == "mastery":
            return list(data.get("choice_from_weapons") or [])
        if kind == "tool":
            return list(data.get("choice_from_tools") or [])
        if kind == "skill_tool":
            return list(data.get("choice_from_skills") or []) + list(
                data.get("choice_from_tools") or []
            )
        # Ignore weapon categories left checked when the mastery fieldset is hidden.
        return (
            list(data.get("choice_from_skills") or [])
            + list(data.get("choice_from_tools") or [])
            + list(data.get("choice_from_feats") or [])
        )

    def clean_level_table(self):
        return parse_level_table(self.cleaned_data.get("level_table"))

    def clean(self):
        data = super().clean()
        kind = data.get("choice_kind") or ""
        count_kind = data.get("choice_count_kind") or "fixed"
        count = data.get("choice_count")
        uses_count = data.get("uses_count")
        restore_kind = data.get("restore_kind")
        restore_with = {"kind": restore_kind} if restore_kind else {}
        if restore_kind == "spell_slot":
            restore_with["min_level"] = data.get("restore_min_level")
        elif restore_kind == "resource":
            restore_with.update(
                resource=data.get("restore_resource"), amount=data.get("restore_amount")
            )
            if "restore_amount" not in self.errors and data.get("restore_amount") is None:
                self.add_error("restore_amount", "Enter the amount to spend.")
        fields = {
            "name": (data.get("name") or "").strip(),
            "level": data.get("level"),
            "description": data.get("description") or "",
            "grants_skills": list(data.get("grants_skills") or []),
            "grants_saves": list(data.get("grants_saves") or []),
            "grants_tools": list(data.get("grants_tools") or []),
            "choice_kind": kind,
            "choice_count": 0 if count_kind == "table" or count is None else count,
            "choice_count_kind": count_kind,
            "choice_timing": data.get("choice_timing") or "build",
            "state_name": (data.get("state_name") or "").strip(),
            "choice_from": self._choice_from(kind),
            "class_role": data.get("class_role") or "any",
            "edition": data.get("edition") or BOTH,
            "uses_kind": data.get("uses_kind") or "",
            "uses_count": 0 if uses_count is None else uses_count,
            "uses_ability": data.get("uses_ability") or "",
            "recharge": data.get("recharge") or "",
            "recharge_dice": rules.normalize_recharge_dice(data.get("recharge_dice")),
            "restore_with": restore_with,
            "resource": data.get("resource") or "",
            "level_table": data.get("level_table") or {},
            "formulas": list(self.instance.formulas) if self.instance else [],
            "is_active": self.instance.is_active if self.instance else True,
        }
        effects = self.effects_formset.collect(
            source_kind="feature", choice_kind=kind, state_name=fields["state_name"]
        )
        if effects is None:
            self.add_error(None, "Fix the effects below.")
        else:
            fields["effects"] = effects
        # Skip rule checks only for fields that already failed basic parsing.
        replaced = {"level": 1, "choice_count": 0, "uses_count": 0, "level_table": {}}
        for key, value in replaced.items():
            if key in self.errors:
                fields[key] = value
        errors = rules.validate_feature(self.club, self.source, fields, instance=self.instance)
        for key, message in errors.items():
            if key in self.errors:
                continue
            if key == "choice_from":
                key = {
                    "feat": "choice_from_feats",
                    "mastery": "choice_from_weapons",
                    "tool": "choice_from_tools",
                }.get(kind, "choice_from_skills")
            elif key == "restore_with":
                if any(
                    field in self.errors
                    for field in (
                        "restore_kind",
                        "restore_min_level",
                        "restore_resource",
                        "restore_amount",
                    )
                ):
                    continue
                key = "restore_kind"
            elif key in ("source", "effects", "formulas") or (
                key == "class_role" and not self.show_class_role
            ):
                key = None
            self.add_error(key, message)
        data.update(fields)
        return data

    def save(self):
        data = self.cleaned_data
        values = {
            key: data[key]
            for key in (
                "name",
                "level",
                "description",
                "grants_skills",
                "grants_saves",
                "grants_tools",
                "choice_kind",
                "choice_count",
                "choice_count_kind",
                "choice_timing",
                "state_name",
                "choice_from",
                "class_role",
                "edition",
                "uses_kind",
                "uses_count",
                "uses_ability",
                "recharge",
                "recharge_dice",
                "restore_with",
                "resource",
                "level_table",
            )
        }
        values["effects"] = data.get("effects", [])
        if self.instance is not None:
            for key, value in values.items():
                setattr(self.instance, key, value)
            note_srd_edit(self.instance)
            self.instance.save()
            return self.instance
        siblings = features_of(self.club, self.source).filter(level=values["level"])
        top = siblings.aggregate(top=Max("sort_order"))["top"] or 0
        return OptionFeature.objects.create(
            club=self.club,
            sort_order=top + 10,
            **{source_field(self.source): self.source},
            **values,
        )


def option_effects_formset(option, data=None):
    """Return the effect rows of a saved option. Each option has its own prefix."""
    return EffectFormSet(data, effects=option.effects, prefix=f"opt{option.pk}")


class FeatureOptionForm(forms.ModelForm):
    """Add or rename one option of a feature."""

    class Meta:
        model = FeatureOption
        fields = ["name", "description", "plain_line", "rule_label", "good_first_pick"]
        labels = TEXT_LABELS
        help_texts = TEXT_HELP
        error_messages = TEXT_ERRORS
        widgets = {
            **text_widgets(),
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }

    def __init__(self, *args, feature, **kwargs):
        super().__init__(*args, **kwargs)
        self.feature = feature
        self.effects_formset = None
        if self.instance.pk:
            self.effects_formset = option_effects_formset(self.instance, self.data or None)
            self.effects_formset.set_hints(
                (self.data.get("description") if self.is_bound else self.instance.description)
                or "",
                source_kind="option",
                dismissed=self.instance.effect_hints_dismissed,
                can_dismiss=True,
            )
            self.carry_values = False

    def with_hint_action(self, post):
        """Keep the posted values and swap in the set after Add this effect or Dismiss."""
        self.effects_formset = apply_hint_action(self.effects_formset, post, self.instance)
        self.carry_values = True
        return self

    def clean(self):
        data = super().clean()
        if self.effects_formset is not None:
            effects = self.effects_formset.collect(
                source_kind="option", state_name=self.feature.state_name
            )
            if effects is None:
                self.add_error(None, "Fix the effects below.")
            else:
                self.instance.effects = effects
        return data

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if not name:
            raise forms.ValidationError("Name is required.")
        taken = FeatureOption.objects.filter(feature=self.feature, name__iexact=name)
        if self.instance.pk:
            taken = taken.exclude(pk=self.instance.pk)
        if taken.exists():
            raise forms.ValidationError(f"This feature already has an option named {name}.")
        return name

    def save(self, commit=True):
        obj = super().save(commit=False)
        if not obj.pk:
            obj.feature = self.feature
            top = FeatureOption.objects.filter(feature=self.feature).aggregate(
                top=Max("sort_order")
            )["top"]
            obj.sort_order = (top or 0) + 10
        note_srd_edit(obj)
        if commit:
            obj.save()
        return obj
