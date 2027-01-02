from django import forms
from django.db.models import Q
from django.forms import BaseInlineFormSet, inlineformset_factory

from accounts import activity
from items.models import Item
from items.widgets import ItemPickerWidget
from ledger.coins import CP_PER_GP, CP_PER_PP, CP_PER_SP, display_parts
from play_sessions.core import club_today
from player_characters.models import Character
from shops.buildings import Building
from shops.widgets import BuildingSelect

from .models import DowntimeAction, DowntimeEntry, DowntimeEntryItem


class PointsForm(forms.Form):
    DIRECTIONS = [("give", "Give"), ("take", "Take")]

    characters = forms.ModelMultipleChoiceField(
        queryset=Character.objects.none(), widget=forms.CheckboxSelectMultiple
    )
    direction = forms.ChoiceField(choices=DIRECTIONS, widget=forms.RadioSelect, initial="give")
    points = forms.IntegerField(min_value=1)
    note = forms.CharField(max_length=500)
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["date"].initial = club_today(club)
        self.fields["characters"].queryset = activity.rank_queryset(
            Character.objects.for_club(club).not_archived().present().order_by("name", "id"),
            activity.club_statuses(club),
            "owner_id",
        )

    def signed_delta(self):
        points = self.cleaned_data["points"]
        return points if self.cleaned_data["direction"] == "give" else -points


class DowntimeActionForm(forms.ModelForm):
    class Meta:
        model = DowntimeAction
        fields = [
            "name",
            "description",
            "cost",
            "per_week_limit",
            "start_date",
            "end_date",
            "building",
        ]
        labels = {"per_week_limit": "Per-week limit"}
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "end_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "building": BuildingSelect,
        }

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        # Left out of a post, this keeps the model default.
        self.fields["building"].required = False

    def clean_building(self):
        return self.cleaned_data.get("building") or Building.INN

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_date"), cleaned.get("end_date")
        if start and end and start > end:
            self.add_error("end_date", "The end date must not be before the start date.")
        return cleaned

    def save(self, commit=True):
        self.instance.club = self.club
        return super().save(commit=commit)


class EntryItemForm(forms.ModelForm):
    class Meta:
        model = DowntimeEntryItem
        fields = ["item", "quantity"]

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        current = self.instance.item_id if self.instance.pk else None
        self.fields["item"].queryset = Item.objects.for_club(club).filter(
            Q(retired=False) | Q(pk=current)
        )
        self.fields["item"].widget = ItemPickerWidget(club=club)


EntryItemFormSet = inlineformset_factory(
    DowntimeEntry,
    DowntimeEntryItem,
    form=EntryItemForm,
    extra=0,
    can_delete=True,
)


class EntryForm(forms.ModelForm):
    # Four plain boxes, posted as coins_pp .. coins_cp like the shared coins widget.
    coins_pp = forms.IntegerField(
        min_value=0, required=False, widget=forms.NumberInput(attrs={"min": 0})
    )
    coins_gp = forms.IntegerField(
        min_value=0, required=False, widget=forms.NumberInput(attrs={"min": 0})
    )
    coins_sp = forms.IntegerField(
        min_value=0, required=False, widget=forms.NumberInput(attrs={"min": 0})
    )
    coins_cp = forms.IntegerField(
        min_value=0, required=False, widget=forms.NumberInput(attrs={"min": 0})
    )

    MORE_OPTIONS = {
        "weight": 1,
        "order": 0,
        "coins_pp": 0,
        "coins_sp": 0,
        "coins_cp": 0,
    }

    class Meta:
        model = DowntimeEntry
        fields = ["label", "weight", "order", "flavour"]
        labels = {"flavour": "Flavor line"}
        widgets = {
            "flavour": forms.Textarea(
                attrs={
                    "rows": 2,
                    "placeholder": "Optional line the player reads, e.g. 'The oven sputters out.'",
                }
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["weight"].widget.attrs["data-weight"] = ""
        if self.instance.pk:
            pp, gp, sp, cp = display_parts(abs(self.instance.coins))
            self.initial.update(coins_pp=pp, coins_gp=gp, coins_sp=sp, coins_cp=cp)

    def clean(self):
        data = super().clean()
        if all(f"coins_{u}" in data for u in ("pp", "gp", "sp", "cp")):
            data["coins"] = (
                (data["coins_pp"] or 0) * CP_PER_PP
                + (data["coins_gp"] or 0) * CP_PER_GP
                + (data["coins_sp"] or 0) * CP_PER_SP
                + (data["coins_cp"] or 0)
            )
        return data

    def more_options_open(self):
        """True when a field under "More options" has an error or a non-default value."""
        for name, default in self.MORE_OPTIONS.items():
            if self[name].errors:
                return True
            value = self[name].value()
            if value in (None, ""):
                value = default
            try:
                if int(value) != default:
                    return True
            except (TypeError, ValueError):
                return True
        return False

    def clean_flavour(self):
        # A flavour *line* must stay one line, even if a textarea let the
        # user press Enter.
        return " ".join(self.cleaned_data["flavour"].split())

    def save(self, commit=True):
        self.instance.coins = self.cleaned_data.get("coins") or 0
        return super().save(commit=commit)


class BaseEntryFormSet(BaseInlineFormSet):
    def __init__(self, *args, club=None, queryset=None, **kwargs):
        self.club = club
        if queryset is None:
            queryset = DowntimeEntry.objects.all()
        super().__init__(*args, queryset=queryset.filter(outcome__isnull=True), **kwargs)

    def _construct_form(self, i, **kwargs):
        form = super()._construct_form(i, **kwargs)
        form.nested = EntryItemFormSet(
            self.data if self.is_bound else None,
            instance=form.instance,
            prefix=f"{form.prefix}-items",
            form_kwargs={"club": self.club},
        )
        return form

    @property
    def empty_form(self):
        form = super().empty_form
        form.nested = EntryItemFormSet(
            None,
            instance=DowntimeEntry(),
            prefix=f"{form.prefix}-items",
            form_kwargs={"club": self.club},
        )
        return form

    def is_valid(self):
        ok = super().is_valid()
        for form in self.forms:
            if self._should_delete(form):
                continue
            if not form.nested.is_valid():
                ok = False
        return ok

    def _should_delete(self, form):
        return self.can_delete and self._should_delete_form(form)

    def save(self, commit=True):
        saved = super().save(commit=commit)
        for form in self.forms:
            if self._should_delete(form):
                continue
            entry = form.instance
            if entry.pk is None:
                continue
            form.nested.instance = entry
            form.nested.save(commit=commit)
        return saved

    def live_chances(self):
        """Attach .chance (percent) to each live form for server rendering."""
        live = [
            f
            for f in self.forms
            if getattr(f, "cleaned_data", None)
            and f.cleaned_data.get("label")
            and not f.cleaned_data.get("DELETE")
        ]
        if not self.is_bound:
            live = [f for f in self.forms if f.instance.pk]
            weights = {f: f.instance.weight for f in live}
        else:
            weights = {f: f.cleaned_data.get("weight") or 0 for f in live}
        total = sum(weights.values())
        for f in self.forms:
            f.chance = weights[f] * 100 / total if f in weights and total else None


EntryFormSet = inlineformset_factory(
    DowntimeAction,
    DowntimeEntry,
    form=EntryForm,
    formset=BaseEntryFormSet,
    extra=0,
    can_delete=True,
)
