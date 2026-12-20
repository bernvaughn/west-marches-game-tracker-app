"""The form and select lists of the "Try a build" page."""

from django import forms

from character_options import rules
from character_options.editions import EDITION_2014, EDITION_2024, EDITION_LABELS, club_edition
from character_options.models import Background, CharacterClass, Species, Subclass

from . import ability_methods, choices

MAX_LEVEL = 20


def _label(row):
    return row.name if row.is_active else f"{row.name} (Archived)"


def _options(model, club):
    return [(str(row.pk), _label(row)) for row in model.objects.for_club(club).order_by("name")]


class PreviewForm(forms.Form):
    """Species, background, edition, ability method and the six scores."""

    species = forms.ChoiceField(required=False)
    background = forms.ChoiceField(required=False)
    edition = forms.ChoiceField(required=False)
    method = forms.ChoiceField(choices=list(ability_methods.METHOD_LABELS.items()), required=False)

    def __init__(self, club, inp, *args, **kwargs):
        super().__init__(*args, **kwargs)
        none = [("", "None")]
        self.fields["species"].choices = none + _options(Species, club)
        self.fields["background"].choices = none + _options(Background, club)
        self.fields["edition"].choices = [
            ("", f"Club edition ({EDITION_LABELS.get(club_edition(club), club_edition(club))})"),
            (EDITION_2014, EDITION_LABELS[EDITION_2014]),
            (EDITION_2024, EDITION_LABELS[EDITION_2024]),
        ]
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
        self.score_fields = [self[short.lower()] for _key, short, _label in rules.ABILITIES]


def class_rows(club, inp, *, extra=False):
    """Return one dict for each class row of the form, with an empty row to fill."""
    classes = list(CharacterClass.objects.for_club(club).order_by("name"))
    subclasses = list(Subclass.objects.for_club(club).order_by("name"))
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
            value = pick.skill or pick.feat_id or pick.option_id or pick.subclass_id
            selected = f"{feature.pk}:{slot.slot}:{value}"
            if value and selected not in dict(options):
                text = pick.value_text() or str(value)
                options.append((selected, f"{text} (Archived)"))
        selects.append(
            {
                "id": f"preview-pick-{feature.pk}-{slot.slot}",
                "label": feature.name + (f" ({slot.slot + 1})" if feature.choice_count > 1 else ""),
                "options": options,
                "selected": selected,
            }
        )
    return selects
