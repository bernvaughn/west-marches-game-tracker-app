"""Forms for club features and their options."""

from django import forms
from django.db.models import Max

from character_options import rules
from character_options.editions import BOTH
from character_options.forms import edition_field
from character_options.models import CharacterClass, FeatureOption, OptionFeature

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
    choice_from_skills = forms.MultipleChoiceField(
        required=False,
        label="Choose from these skills",
        choices=[(key, label) for key, label, _ability in rules.SKILLS],
        widget=forms.CheckboxSelectMultiple(attrs={"class": "row row-cols-2 row-cols-md-3 g-1"}),
    )
    choice_from_feats = forms.MultipleChoiceField(
        required=False,
        label="Choose from these feat categories",
        choices=rules.FEAT_CATEGORIES,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "row row-cols-2 row-cols-md-3 g-1"}),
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

    def __init__(self, *args, club, source, instance=None, **kwargs):
        if instance is not None and not args:
            kwargs.setdefault("initial", self._initial_from(instance))
        super().__init__(*args, **kwargs)
        self.club = club
        self.source = source
        self.instance = instance
        # Only a class feature shows the role; a role posted on another source meets the rule.
        self.show_class_role = isinstance(source, CharacterClass)
        if not isinstance(source, CharacterClass):
            # Hide the subclass kind here; the field still accepts it so the rule speaks.
            self.fields["choice_kind"].widget.choices = [
                c for c in rules.CHOICE_KINDS if c[0] != "subclass"
            ]

    @staticmethod
    def _initial_from(feature):
        initial = {
            "name": feature.name,
            "level": feature.level,
            "description": feature.description,
            "grants_skills": feature.grants_skills,
            "grants_saves": feature.grants_saves,
            "choice_kind": feature.choice_kind,
            "choice_count": feature.choice_count,
            "class_role": feature.class_role,
            "edition": feature.edition,
        }
        if feature.choice_kind == "feat":
            initial["choice_from_feats"] = feature.choice_from
        else:
            initial["choice_from_skills"] = feature.choice_from
        return initial

    def _choice_from(self, kind):
        data = self.cleaned_data
        if kind in ("skill", "expertise"):
            return list(data.get("choice_from_skills") or [])
        if kind == "feat":
            return list(data.get("choice_from_feats") or [])
        # Any ticked box with no matching kind is stray input the rule must refuse.
        return list(data.get("choice_from_skills") or []) + list(
            data.get("choice_from_feats") or []
        )

    def clean(self):
        data = super().clean()
        kind = data.get("choice_kind") or ""
        count = data.get("choice_count")
        fields = {
            "name": (data.get("name") or "").strip(),
            "level": data.get("level"),
            "description": data.get("description") or "",
            "grants_skills": list(data.get("grants_skills") or []),
            "grants_saves": list(data.get("grants_saves") or []),
            "choice_kind": kind,
            "choice_count": 0 if count is None else count,
            "choice_from": self._choice_from(kind),
            "class_role": data.get("class_role") or "any",
            "edition": data.get("edition") or BOTH,
            "is_active": self.instance.is_active if self.instance else True,
        }
        # Skip rule checks only for fields that already failed basic parsing.
        for key in ("level", "choice_count"):
            if key in self.errors:
                fields[key] = 0 if key == "choice_count" else 1
        errors = rules.validate_feature(self.club, self.source, fields, instance=self.instance)
        for key, message in errors.items():
            if key in self.errors:
                continue
            if key == "choice_from":
                key = "choice_from_feats" if kind == "feat" else "choice_from_skills"
            elif key == "source" or (key == "class_role" and not self.show_class_role):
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
                "choice_kind",
                "choice_count",
                "choice_from",
                "class_role",
                "edition",
            )
        }
        if self.instance is not None:
            for key, value in values.items():
                setattr(self.instance, key, value)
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


class FeatureOptionForm(forms.ModelForm):
    """Add or rename one option of a feature."""

    class Meta:
        model = FeatureOption
        fields = ["name", "description"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }

    def __init__(self, *args, feature, **kwargs):
        super().__init__(*args, **kwargs)
        self.feature = feature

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
        if commit:
            obj.save()
        return obj
