"""Form for one pick card."""

from django import forms

from character_options import effects as effect_rules
from character_options import rules
from core.formatting import format_modifier

from . import choices


class PickForm(forms.Form):
    """Pick one allowed value for one slot, with an optional note."""

    def __init__(self, *args, allowed, kind, **kwargs):
        super().__init__(*args, **kwargs)
        self._allowed = {a.key: a for a in allowed}
        options = [(a.key, a.label) for a in allowed]
        if kind == "feat":
            # A select cannot hold a badge, so the label carries the mark.
            options = [
                (a.key, f"{a.label} (SRD)" if getattr(a.value, "is_srd", False) else a.label)
                for a in allowed
            ]
            self.fields["value"] = forms.ChoiceField(
                choices=[("", "Choose a feat")] + options, label="Feat"
            )
        elif kind == "mastery":
            simple, martial = [], []
            for entry in allowed:
                group = simple if entry.value.weapon_category.startswith("simple_") else martial
                group.append((entry.key, entry.label))
            choices = [("", "Choose a weapon")]
            choices += [
                (name, group)
                for name, group in (("Simple weapons", simple), ("Martial weapons", martial))
                if group
            ]
            self.fields["value"] = forms.ChoiceField(choices=choices, label="Weapon")
        elif kind in ("tool", "skill_tool"):
            # Up to 39 tools are too many radios on a phone, so use a select.
            if kind == "tool":
                choices = [("", "Choose a tool")] + options
            else:
                skills = [o for o in options if o[0] in rules.SKILL_KEYS]
                tools = [o for o in options if o[0] not in rules.SKILL_KEYS]
                choices = [("", "Choose a skill or tool")]
                choices += [
                    (name, group) for name, group in (("Skills", skills), ("Tools", tools)) if group
                ]
            self.fields["value"] = forms.ChoiceField(
                choices=choices, label="Tool" if kind == "tool" else "Skill or tool"
            )
        else:
            self.fields["value"] = forms.ChoiceField(
                choices=options, widget=forms.RadioSelect, label="Your pick"
            )
        self.fields["note"] = forms.CharField(
            max_length=rules.NOTE_MAX, required=False, label="Note (optional)"
        )

    def cleaned_value(self):
        """Return the allowed value object for the chosen key."""
        return self._allowed[self.cleaned_data["value"]].value


ORDINALS = ("First", "Second", "Third", "Fourth", "Fifth", "Sixth")


class PartsForm:
    """One select per part of each choice effect. Not a Django form: it reads a POST."""

    def __init__(self, effects, prefix, data=None, blocked=None):
        self.prefix = prefix
        self.effects = effects
        self.rows = []
        for effect in effects:
            target = effect_rules.TARGETS[effect["target"]]
            choose = effect["choose"]
            allowed = set(choose.get("from") or target.keys)
            order = {
                "ability": [k for k, _short, _label in rules.ABILITIES],
                "skill": [k for k, _label, _ability in rules.SKILLS],
            }.get(target.key)
            keys = [k for k in order if k in allowed] if order else sorted(allowed)
            gone = (blocked or {}).get(effect["id"], ())
            emptied = bool(gone) and bool(keys) and all(k in gone for k in keys)
            keys = [k for k in keys if k not in gone]
            options = [("", "Choose")] + [(k, target.key_label(k)) for k in keys]
            count = choose["count"]
            fixed = target.key == "ability" and effect.get("amount") == "fixed"
            value = effect.get("value", 0)
            hint = ""
            if fixed and count >= 2 and choose.get("same_max", 1) >= 2:
                hint = f"Pick one ability twice for {format_modifier(value * 2)}."
            if emptied:
                hint = "You already have proficiency in every save."
            for n in range(count):
                label = f"Part {n + 1} of {count}"
                if fixed and n < len(ORDINALS):
                    label = f"{ORDINALS[n]} {format_modifier(value)}"
                name = f"{prefix}-part-{effect['id']}-{n}"
                self.rows.append(
                    {
                        "effect_id": effect["id"],
                        "name": name,
                        "label": label,
                        "hint": hint if n == count - 1 or emptied else "",
                        "options": options,
                        "selected": (data or {}).get(name, ""),
                        "description": effect_rules.describe(effect) if n == 0 else "",
                    }
                )

    def parts(self):
        """Return ``{effect id: [keys]}`` from the filled selects."""
        found = {}
        for row in self.rows:
            if row["selected"]:
                found.setdefault(row["effect_id"], []).append(row["selected"])
        return found

    def result_text(self):
        """Return the chosen parts in words, such as "Strength +2, Wisdom +1"."""
        return choices.effects_parts_text(self.effects, self.parts())

    def complete(self):
        return bool(self.rows) and all(row["selected"] for row in self.rows)

    def __bool__(self):
        return bool(self.rows)
