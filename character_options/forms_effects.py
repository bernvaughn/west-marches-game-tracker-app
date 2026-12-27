"""Rows of effects for the feat, feature and option forms.

An admin sees the saved effects plus two blank rows. ``EffectFormSet.collect`` turns the
posted rows into the stored list, keeps saved ids and puts each message on its own row.
"""

import json
import re

from django import forms
from django.core.exceptions import ValidationError
from django.forms import formset_factory

from character_options import effect_hints, rules
from character_options import effects as effect_rules

_TEXT = {"class": "form-select"}
_NUMBER = {"class": "form-control", "inputmode": "numeric"}
_ROW_MESSAGE = re.compile(r"^Effect (\d+): (.*)$", re.S)
_EMPTY = (None, "", [])

_ABILITY_CHOICES = [(key, label) for key, _short, label in rules.ABILITIES]
_SKILL_CHOICES = [(key, label) for key, label, _ability in rules.SKILLS]
_TARGET_CHOICES = [("", "No target")] + [(t.key, t.label) for t in effect_rules.TARGETS.values()]
_KEY_CHOICES = [
    ("", "No key"),
    (effect_rules.CHOICE, "Player choice"),
    ("Ability or save", _ABILITY_CHOICES),
    ("Skill", [(effect_rules.ALL_SKILLS, "All skills")] + _SKILL_CHOICES),
    ("Damage type", rules.DAMAGE_TYPES),
    ("Weapon attack", list(effect_rules.TARGETS["attack"].key_labels.items())),
    ("Weapon proficiency", list(effect_rules.TARGETS["weapon_training"].key_labels.items())),
    ("Armor training", list(effect_rules.TARGETS["armor_training"].key_labels.items())),
]


class EffectRowForm(forms.Form):
    """One effect. Every field is optional here; ``effect_errors`` judges the whole row."""

    id = forms.CharField(required=False, widget=forms.HiddenInput)
    target = forms.ChoiceField(
        required=False, choices=_TARGET_CHOICES, widget=forms.Select(attrs=_TEXT)
    )
    key = forms.ChoiceField(
        required=False,
        label="Key",
        choices=_KEY_CHOICES,
        widget=forms.Select(attrs=_TEXT),
    )
    choose_count = forms.IntegerField(
        required=False, label="Choice count", widget=forms.NumberInput(attrs=_NUMBER)
    )
    choose_from = forms.MultipleChoiceField(
        required=False,
        label="Choose from",
        choices=_ABILITY_CHOICES + _SKILL_CHOICES + rules.DAMAGE_TYPES,
        help_text="Leave empty to allow any.",
        widget=forms.SelectMultiple(attrs={"class": "form-select", "size": 4}),
    )
    same_max = forms.IntegerField(
        required=False, label="Same max", widget=forms.NumberInput(attrs=_NUMBER)
    )
    amount = forms.ChoiceField(
        required=False,
        initial="fixed",
        choices=effect_rules.AMOUNTS,
        widget=forms.Select(attrs=_TEXT),
    )
    value = forms.IntegerField(required=False, widget=forms.NumberInput(attrs=_NUMBER))
    ability = forms.ChoiceField(
        required=False,
        choices=[("", "No ability")] + _ABILITY_CHOICES,
        widget=forms.Select(attrs=_TEXT),
    )
    cap = forms.IntegerField(required=False, widget=forms.NumberInput(attrs=_NUMBER))
    condition = forms.ChoiceField(
        required=False,
        initial="always",
        choices=effect_rules.CONDITIONS,
        widget=forms.Select(attrs=_TEXT),
    )
    with_save = forms.BooleanField(
        required=False,
        label="Also give save proficiency",
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )


def effect_rows(effects):
    """Return the row initial values for a stored effects list."""
    rows = []
    for effect in effects or []:
        choose = effect.get("choose") or {}
        rows.append(
            {
                "id": effect.get("id", ""),
                "target": effect.get("target", ""),
                "key": effect.get("key", ""),
                "choose_count": choose.get("count"),
                "choose_from": list(choose.get("from") or []),
                "same_max": choose.get("same_max") if choose else None,
                "amount": effect.get("amount", "fixed"),
                "value": effect.get("value", 0),
                "ability": effect.get("ability", ""),
                "cap": effect.get("cap"),
                "condition": effect.get("condition", "always"),
                "with_save": bool(effect.get("with_save")),
            }
        )
    return rows


def _is_blank(data):
    keys = ("target", "key", "value", "cap", "choose_count", "choose_from", "same_max", "ability")
    return all(data.get(key) in _EMPTY for key in keys) and not data.get("with_save")


HINT_APPLY = "effect_hint_apply"
HINT_DISMISS = "effect_hint_dismiss"


def is_hint_action(post):
    """Return True when the post came from the Add this effect or Dismiss button."""
    return HINT_APPLY in post or HINT_DISMISS in post


def _fresh_id(taken):
    n = 1
    while f"e{n}" in taken:
        n += 1
    return f"e{n}"


class BaseEffectFormSet(forms.BaseFormSet):
    """Effect rows for one item."""

    def __init__(self, data=None, *, effects, prefix, rows=None):
        self.saved = list(effects or [])
        self.posted = data is not None and f"{prefix}-TOTAL_FORMS" in data
        super().__init__(
            data if self.posted else None,
            initial=effect_rows(self.saved) if rows is None else rows,
            prefix=prefix,
        )
        self.hints = []
        self.can_dismiss = False
        self.notice = ""
        self._hint_args = None

    @property
    def field_rules_json(self):
        return json.dumps(effect_rules.field_rules())

    def _summary(self, form):
        if self.is_bound or not form.initial.get("id") or _is_blank(form.initial):
            return ""
        # A hint action rebuilds an unbound form with posted strings.
        try:
            cleaned = {
                name: field.clean(form.initial.get(name)) for name, field in form.fields.items()
            }
        except ValidationError:
            return ""
        effect = self._row(cleaned, cleaned["id"])
        if "choose" in effect and effect["choose"]["count"] is None:
            return ""
        return effect_rules.describe(effect)

    def _row_values(self):
        """Return the values of each row that is not blank and not ticked Remove."""
        rows = []
        for form in self.forms:
            if form["DELETE"].value():
                continue
            values = {name: form[name].value() for name in form.fields if name != "DELETE"}
            if not _is_blank(values):
                rows.append(values)
        return rows

    def set_hints(self, description, *, source_kind, dismissed, can_dismiss):
        """Find the rules in the text that no row carries. Reads the rows as they show now."""
        self._hint_args = (description, source_kind, list(dismissed or []), can_dismiss)
        self._refresh_hints()

    def _refresh_hints(self):
        description, source_kind, dismissed, can_dismiss = self._hint_args
        self.can_dismiss = can_dismiss
        shown = [
            {"target": row["target"] or "", "key": row["key"] or ""} for row in self._row_values()
        ]
        self.hints = effect_hints.find_hints(
            description, shown, source_kind=source_kind, dismissed=dismissed
        )

    def hint(self, key):
        """Return the hint with this key, or None. A key the text does not give is ignored."""
        return next((h for h in self.hints if h.key == key), None)

    def as_unbound(self, *, preset=None, dismissed=None):
        """Return an unbound set that shows the posted rows, without errors.

        Blank rows and rows ticked Remove are left out. ``preset`` is a hint. Its effect
        fills the first blank row. Nothing saves.
        """
        rows = self._row_values()
        notice = ""
        if preset is not None:
            if len(rows) >= effect_rules.EFFECTS_MAX:
                notice = (
                    f"All {effect_rules.EFFECTS_MAX} effect rows are in use. "
                    "Remove one, then add this effect."
                )
            else:
                rows.append(effect_rows([{**preset.effect, "id": ""}])[0])
        fresh = type(self)(effects=self.saved, prefix=self.prefix, rows=rows)
        fresh.notice = notice
        if self._hint_args is not None:
            description, source_kind, old, can_dismiss = self._hint_args
            fresh.set_hints(
                description,
                source_kind=source_kind,
                dismissed=old if dismissed is None else dismissed,
                can_dismiss=can_dismiss,
            )
        return fresh

    def add_fields(self, form, index):
        super().add_fields(form, index)
        form.fields["DELETE"].label = "Remove this effect"
        form.effect_summary = self._summary(form)

    def _kept(self):
        return [
            form
            for form in self.forms
            if not form.cleaned_data.get("DELETE") and not _is_blank(form.cleaned_data)
        ]

    @staticmethod
    def _row(data, effect_id):
        target, key = data.get("target"), data.get("key")
        if target in effect_rules.TARGETS:
            visible = effect_rules.visible_fields(target, key, data.get("amount") or "fixed")
            # Use the normal row defaults for omitted fields. A single amount is implied.
            fields = set(visible)
            if "choose" in visible:
                fields.update(("choose_count", "choose_from", "same_max"))
            data = {name: data.get(name) for name in fields}
            if "amount" not in visible:
                data["amount"] = effect_rules.amounts_for(target, key)[0]

        effect = {
            "id": effect_id,
            "target": data.get("target") or "",
            "key": data.get("key") or "",
            "amount": data.get("amount") or "fixed",
            "value": 0 if data.get("value") is None else data["value"],
            "ability": data.get("ability") or "",
            "cap": data.get("cap"),
            "condition": data.get("condition") or "always",
        }
        if effect["key"] == effect_rules.CHOICE or any(
            data.get(k) not in _EMPTY for k in ("choose_count", "choose_from", "same_max")
        ):
            effect["choose"] = {
                "count": data.get("choose_count"),
                "from": list(data.get("choose_from") or []),
                "same_max": data.get("same_max") or 1,
            }
        if data.get("with_save"):
            effect["with_save"] = True
        return effect

    def _ids(self, kept):
        """Return one id for each kept row. A posted id stays only if a saved effect has it."""
        saved = {e.get("id") for e in self.saved if isinstance(e, dict)}
        used = set()
        ids = []
        for form in kept:
            posted = form.cleaned_data.get("id")
            if posted in saved and posted not in used:
                used.add(posted)
                ids.append(posted)
            else:
                ids.append(None)
        taken = saved | used
        for n, effect_id in enumerate(ids):
            if effect_id is None:
                ids[n] = _fresh_id(taken)
                taken.add(ids[n])
        return ids

    def collect(self, *, source_kind, choice_kind="", state_name=""):
        """Return the effects list, or None when a row is wrong.

        Each message from ``effect_errors`` lands on its row. Other messages land on the set.
        """
        if not self.posted:
            return effect_rules.normalize(self.saved)
        if not self.is_valid():
            return None
        kept = self._kept()
        ids = self._ids(kept)
        effects = effect_rules.normalize(
            [self._row(form.cleaned_data, eid) for form, eid in zip(kept, ids, strict=True)]
        )
        problems = effect_rules.effect_errors(
            effects, source_kind=source_kind, choice_kind=choice_kind, state_name=state_name
        )
        for message in problems:
            found = _ROW_MESSAGE.match(message)
            if found and 1 <= int(found.group(1)) <= len(kept):
                kept[int(found.group(1)) - 1].add_error(None, found.group(2))
            else:
                self._non_form_errors.append(message)
        return None if problems else effects


EffectFormSet = formset_factory(
    EffectRowForm,
    formset=BaseEffectFormSet,
    extra=2,
    can_delete=True,
    max_num=effect_rules.EFFECTS_MAX + 2,
    absolute_max=effect_rules.EFFECTS_MAX + 2,
)


def apply_hint_action(formset, post, instance):
    """Return an unbound set after Add this effect or Dismiss. Only the dismissal saves.

    The key must be one the posted text gives. Any other key changes nothing.
    """
    dismiss_key = post.get(HINT_DISMISS)
    if dismiss_key:
        if instance is not None and instance.pk and formset.hint(dismiss_key):
            saved = list(instance.effect_hints_dismissed or [])
            if dismiss_key not in saved:
                saved.append(dismiss_key)
                instance.effect_hints_dismissed = saved
                instance.save(update_fields=["effect_hints_dismissed"])
        dismissed = instance.effect_hints_dismissed if instance is not None else None
        return formset.as_unbound(dismissed=dismissed)
    return formset.as_unbound(preset=formset.hint(post.get(HINT_APPLY)))
