"""The form and select lists of the "Try a build" page."""

from django import forms
from django.db.models import Q

from character_options import rules
from character_options.background_notes import no_rules_label, no_rules_notes
from character_options.editions import (
    EDITION_2014,
    EDITION_2024,
    EDITION_LABELS,
    club_edition,
    edition_q,
)
from character_options.models import Background, CharacterClass, Species, Subclass

from . import ability_methods, ability_scores, choices, preview

MAX_LEVEL = 20


def _label(row):
    return row.name if row.is_active else f"{row.name} (Archived)"


def _rows(model, club, scope):
    """Return the rows a scope may list: all for staff, active ones of the club edition if not."""
    rows = model.objects.for_club(club)
    if scope is preview.Scope.PLAYER:
        edition = club_edition(club)
        rows = rows.filter(is_active=True).filter(edition_q(edition) | Q(edition=""))
    return rows.order_by("name")


def _options(model, club, scope, unruled=None, club_admin=False):
    """Return (pk, label) choices; rows with no rules data come last, each group in order."""
    unruled = unruled or {}
    plain, last = [], []
    for row in _rows(model, club, scope):
        if row.name in unruled:
            last.append((str(row.pk), f"{_label(row)} {no_rules_label(club_admin)}"))
        else:
            plain.append((str(row.pk), _label(row)))
    return plain + last


def method_help(club):
    """Return one line that tells a player the enabled score methods."""
    ruleset = ability_scores.rules_for(club)
    parts = []
    for method in preview.enabled_methods(club):
        if method == "array":
            parts.append("Standard array: " + ", ".join(map(str, ability_methods.STANDARD_ARRAY)))
        elif method == "point_buy":
            parts.append(f"Point buy: {ruleset.point_buy_budget} points, scores 8 to 15")
        elif method == "roll":
            parts.append("Roll: scores 3 to 18")
        else:
            parts.append("Free entry: scores 1 to 30")
    return ". ".join(parts) + "." if parts else ""


class PreviewForm(forms.Form):
    """Species, background, edition, ability method and the six scores."""

    species = forms.ChoiceField(required=False)
    background = forms.ChoiceField(required=False)
    edition = forms.ChoiceField(required=False)
    method = forms.ChoiceField(choices=list(ability_methods.METHOD_LABELS.items()), required=False)

    def __init__(self, club, inp, *args, scope=preview.Scope.STAFF, club_admin=False, **kwargs):
        super().__init__(*args, **kwargs)
        none = [("", "None")]
        self.fields["species"].choices = none + _options(Species, club, scope)
        unruled = no_rules_notes(club, club_admin=club_admin)
        self.fields["background"].choices = none + _options(
            Background, club, scope, unruled, club_admin
        )
        name = (
            Background.objects.for_club(club)
            .filter(pk=inp.background_id)
            .values_list("name", flat=True)
            .first()
        )
        self.background_note = unruled.get(name, "")
        club_label = EDITION_LABELS.get(club_edition(club), club_edition(club))
        self.fields["edition"].choices = [("", f"Club edition ({club_label})")]
        if scope is preview.Scope.STAFF:
            self.fields["edition"].choices += [
                (EDITION_2014, EDITION_LABELS[EDITION_2014]),
                (EDITION_2024, EDITION_LABELS[EDITION_2024]),
            ]
        else:
            enabled = preview.enabled_methods(club)
            self.fields["method"].choices = [(m, ability_methods.METHOD_LABELS[m]) for m in enabled]
        for _key, short, label in rules.ABILITIES:
            self.fields[short.lower()] = forms.IntegerField(
                label=label, min_value=1, max_value=30, initial=10
            )
        self.initial = {
            "species": inp.species_id or "",
            "background": inp.background_id or "",
            "edition": inp.edition,
            "method": inp.ability_method,
            **{short.lower(): inp.scores.get(key, 10) for key, short, _label in rules.ABILITIES},
        }
        for name, field in self.fields.items():
            field.widget.attrs["class"] = (
                "form-select" if isinstance(field, forms.ChoiceField) else "form-control"
            )
            field.widget.attrs["id"] = f"preview-{name}"
        if scope is preview.Scope.PLAYER and preview.enabled_methods(club) == ["roll"]:
            for _key, short, _label in rules.ABILITIES:
                self.fields[short.lower()].min_value = 3
                self.fields[short.lower()].max_value = 18
                self.fields[short.lower()].widget.attrs.update({"min": 3, "max": 18})
        if scope is preview.Scope.PLAYER:
            self.fields["method"].widget.attrs["aria-describedby"] = "preview-method-help"
        self.score_fields = [self[short.lower()] for _key, short, _label in rules.ABILITIES]


def class_rows(club, inp, *, extra=False, scope=preview.Scope.STAFF):
    """Return one dict for each class row of the form, with an empty row to fill."""
    classes = list(_rows(CharacterClass, club, scope))
    subclasses = list(_rows(Subclass, club, scope))
    picks = [(p.class_id, p.level, p.subclass_id) for p in inp.classes]
    if not picks or extra:
        picks.append((None, 1, None))
    rows = []
    for index, (class_id, level, subclass_id) in enumerate(picks, 1):
        rows.append(
            {
                "number": index,
                "class_id": class_id,
                "level": level,
                "subclass_id": subclass_id,
                "classes": [(c.pk, _label(c)) for c in classes],
                "levels": range(1, MAX_LEVEL + 1),
                "subclasses": [
                    (s.pk, _label(s)) for s in subclasses if s.character_class_id == class_id
                ],
            }
        )
    return rows


def choice_selects(character, state):
    """Return one dict for each choice slot the build offers, with its allowed values."""
    selects = []
    for slot in state.slots:
        feature = slot.feature
        if feature.choice_kind == "subclass" or (not slot.pickable and slot.pick is None):
            continue
        allowed = choices.allowed_values(character, feature, slot=slot.slot, build=state)
        options = [(f"{feature.pk}:{slot.slot}:{a.key}", a.label) for a in allowed]
        pick = slot.pick
        selected = ""
        if pick is not None:
            value = (
                pick.skill or pick.feat_id or pick.option_id or pick.subclass_id or pick.weapon_id
            )
            selected = f"{feature.pk}:{slot.slot}:{value}"
            if value and selected not in dict(options):
                text = pick.value_text() or str(value)
                options.append((selected, f"{text} (Archived)"))
        selects.append(
            {
                "id": f"preview-pick-{feature.pk}-{slot.slot}",
                "label": feature.name + (f" ({slot.slot + 1})" if slot.count > 1 else ""),
                "options": options,
                "selected": selected,
            }
        )
    return selects
