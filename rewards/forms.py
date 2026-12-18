from django import forms
from django.core.exceptions import ValidationError
from django.forms import formset_factory

from accounts.features import feature_enabled
from items.models import Item
from items.widgets import ItemPickerWidget
from ledger.coins import CoinsField
from play_sessions.core import to_club_local

from .services import MAX_LINES

BEFORE = "before"
BOTH = "Pick an item or type a name, not both."
DUPLICATE_ITEM = "Each item can appear only once."
NO_ASK = "Tick loot, XP or downtime points."
BLANK_HELP = "Leave blank for whatever the game master gave the table."


class RequestLineForm(forms.Form):
    item = forms.ModelChoiceField(queryset=Item.objects.none(), required=False, label="Item")
    text = forms.CharField(
        max_length=200, required=False, label="Or type an item not in the catalogue"
    )
    quantity = forms.IntegerField(min_value=1, max_value=999, initial=1, required=False)

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["item"].queryset = Item.objects.for_club(club).filter(retired=False)
        self.fields["item"].widget = ItemPickerWidget(
            club=club, attrs={"placeholder": "Search items..."}
        )

    def clean(self):
        data = super().clean()
        item, text = data.get("item"), (data.get("text") or "").strip()
        data["text"] = text
        if item and text:
            raise ValidationError(BOTH)
        if not item and not text:
            return {}
        if not data.get("quantity"):
            data["quantity"] = 1
        return data


class BaseRequestLineFormSet(forms.BaseFormSet):
    def live(self):
        return [f.cleaned_data for f in self.forms if getattr(f, "cleaned_data", None)]

    def clean(self):
        if any(self.errors):
            return
        items = [d["item"] for d in self.live() if d.get("item")]
        if len(items) != len(set(items)):
            raise ValidationError(DUPLICATE_ITEM)

    def lines(self):
        return [(d.get("item"), d["text"], d["quantity"]) for d in self.live()]


RequestLineFormSet = formset_factory(
    RequestLineForm,
    formset=BaseRequestLineFormSet,
    extra=MAX_LINES,
    max_num=MAX_LINES,
    absolute_max=MAX_LINES,
    validate_max=True,
)


class RequestForm(forms.Form):
    session = forms.ChoiceField(label="Session")
    ask_loot = forms.BooleanField(required=False, label="Loot")
    ask_xp = forms.BooleanField(required=False, label="XP")
    ask_points = forms.BooleanField(required=False, label="Downtime points")
    coins = CoinsField(required=False, label="Coins")
    xp = forms.IntegerField(min_value=1, required=False, label="XP", help_text=BLANK_HELP)
    points = forms.IntegerField(
        min_value=1, required=False, label="Downtime points", help_text=BLANK_HELP
    )
    source = forms.CharField(max_length=200, label="Where did it come from?")

    def __init__(self, *args, character, sessions, **kwargs):
        super().__init__(*args, **kwargs)
        self.sessions = {str(s.pk): s for s in sessions}
        choices = [
            (str(s.pk), f"{s.title}, {to_club_local(character.club, s.starts_at):%d %b %Y}")
            for s in sessions
        ]
        self.fields["session"].choices = choices + [(BEFORE, "Before joining the app")]
        self.points_on = feature_enabled(character.club, "downtime")
        if not self.points_on:
            del self.fields["ask_points"]
            del self.fields["points"]

    def clean_session(self):
        return self.sessions.get(self.cleaned_data["session"])

    def clean_coins(self):
        return self.cleaned_data.get("coins") or 0
