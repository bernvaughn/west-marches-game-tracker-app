"""The notes and conditions form of a play copy."""

from django import forms

from .models import NOTES_MAX

CONDITIONS_MAX = 10
CONDITION_MAX = 60


class NotesForm(forms.Form):
    notes = forms.CharField(required=False, strip=False, widget=forms.Textarea)
    new_condition = forms.CharField(required=False, max_length=CONDITION_MAX)
    remove = forms.IntegerField(required=False, min_value=0)

    def clean_notes(self):
        text = (self.cleaned_data.get("notes") or "").replace("\r\n", "\n").replace("\r", "\n")
        if len(text) > NOTES_MAX:
            raise forms.ValidationError(f"Notes can hold at most {NOTES_MAX} characters.")
        if "\x00" in text:
            raise forms.ValidationError("Notes cannot hold a NUL character.")
        return text

    def clean(self):
        cleaned = super().clean()
        field = forms.CharField(max_length=CONDITION_MAX)
        items = [c.strip() for c in self.data.getlist("conditions")]
        items = [c for c in items if c]
        extra = (cleaned.get("new_condition") or "").strip()
        if extra:
            items.append(extra)
        index = cleaned.get("remove")
        if index is not None and index < len(items):
            del items[index]
        result, seen = [], set()
        for item in items:
            try:
                item = field.clean(item)
            except forms.ValidationError:
                self.add_error(None, f"A condition holds at most {CONDITION_MAX} characters.")
                return cleaned
            if item.casefold() not in seen:
                seen.add(item.casefold())
                result.append(item)
        if len(result) > CONDITIONS_MAX:
            self.add_error(None, f"A play copy holds at most {CONDITIONS_MAX} conditions.")
        cleaned["conditions"] = result
        return cleaned
