class EnchantmentForm(forms.ModelForm):
    """Form for creating or editing an enchantment (club scoped)."""

    class Meta:
        model = Enchantment
        fields = [
            "name_pattern",
            "flat_cp",
            "rarity",
            "description",
            "traits",
            "gm_details",
            "no_starting_equipment",
            "cannot_be_removed",
            "choice_label",
            "choices",
            "retired",
            "tags_added",
            "tags_removed",
            "require_all",
            "require_any",
            "require_none",
        ]
        widgets = {
            "name_pattern": forms.TextInput(attrs={"class": "form-control"}),
            "flat_cp": forms.NumberInput(attrs={"min": 0, "class": "form-control"}),
            "rarity": forms.Select(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "traits": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "gm_details": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "choice_label": forms.TextInput(attrs={"class": "form-control"}),
            "choices": forms.TextInput(attrs={"class": "form-control"}),
            "retired": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "tags_added": forms.CheckboxSelectMultiple(attrs={"class": "form-control"}),
            "tags_removed": forms.CheckboxSelectMultiple(attrs={"class": "form-control"}),
            "require_all": forms.CheckboxSelectMultiple(attrs={"class": "form-control"}),
            "require_any": forms.CheckboxSelectMultiple(attrs={"class": "form-control"}),
            "require_none": forms.CheckboxSelectMultiple(attrs={"class": "form-control"}),
        }