from django import forms
from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.permissions import club_admin_required
from accounts.scoping import club_get_object_or_404, club_queryset
from items.models import Item
from items.traits import parse_traits
from ledger.coins import CoinsField, format_coins

from ..change_kinds.item import (
    ChangeInvalid,
    clean_proposed_tags,
    tag_rows,
)
from ..models import ProposedItem
from ..services.items_decide import (
    NAME_TAKEN,
    AlreadyDecided,
    ItemDecisionError,
    approve_locked,
    lock_pending,
)
from ..services.items_decide import reject as reject_item
from ..services.plan_room import flash_limit

FILTERS = ["pending", "approved", "rejected", "all"]


class ProposedItemForm(forms.ModelForm):
    value = CoinsField(required=False, label="Value")
    description = forms.CharField(required=False, max_length=5000, widget=forms.Textarea)
    tags = forms.CharField(
        required=False,
        max_length=5000,
        label="Tags",
        help_text=(
            "Separate tags with commas. A name that is not a club tag yet is created "
            "when you approve."
        ),
    )
    details = forms.CharField(required=False, max_length=5000, widget=forms.Textarea)
    gm_details = forms.CharField(
        required=False,
        max_length=5000,
        widget=forms.Textarea,
        label="GM-only details",
    )

    class Meta:
        model = ProposedItem
        fields = ["name", "description", "tags", "details", "gm_details"]

    def __init__(self, *args, club, **kwargs):
        super().__init__(*args, **kwargs)
        self.club = club
        if self.instance.pk:
            self.initial["value"] = self.instance.value_cp
            self.initial["tags"] = ", ".join(self.instance.tags or [])

    def clean_tags(self):
        names = parse_traits(self.cleaned_data.get("tags") or "")
        try:
            return clean_proposed_tags(self.club, names)
        except ChangeInvalid as exc:
            message = str(exc.errors.get("tags") or exc)
            raise forms.ValidationError(message.removeprefix("tags: ")) from None

    def clean_name(self):
        name = self.cleaned_data["name"].strip()
        if Item.objects.for_club(self.club).filter(retired=False, name__iexact=name).exists():
            raise forms.ValidationError(NAME_TAKEN)
        return name

    def save(self, commit=True):
        self.instance.value_cp = self.cleaned_data.get("value") or 0
        return super().save(commit=commit)


def _detail(request, p, form, status=200):
    return render(
        request,
        "agent_access/items/detail.html",
        {
            "p": p,
            "form": form,
            "tag_rows": tag_rows(request.club, p.tags),
            "value_text": format_coins(p.value_cp) if p.value_cp else "",
        },
        status=status,
    )


@club_admin_required
def proposed_item_list(request, club_slug):
    status = request.GET.get("status", "pending")
    if status not in FILTERS:
        status = "pending"
    qs = club_queryset(request, ProposedItem).select_related("connection", "connection__user")
    if status != "all":
        qs = qs.filter(status=status)
    rows = [
        {"p": p, "value": format_coins(p.value_cp) if p.value_cp else ""}
        for p in qs.order_by("-created", "-pk")
    ]
    return render(
        request,
        "agent_access/items/list.html",
        {"rows": rows, "status": status, "filters": FILTERS},
    )


@club_admin_required
def proposed_item_detail(request, club_slug, pk):
    p = club_get_object_or_404(request, ProposedItem, pk=pk)
    pending = p.status == ProposedItem.Status.PENDING
    if request.method == "POST":
        if not pending:
            messages.info(request, f"This proposal is already {p.status}.")
            return redirect("agent_access:proposed_item_detail", club_slug=club_slug, pk=p.pk)
        form = ProposedItemForm(request.POST, instance=p, club=request.club)
        if form.is_valid():
            form.save()
            messages.success(request, "Changes saved.")
            return redirect("agent_access:proposed_item_detail", club_slug=club_slug, pk=p.pk)
        return _detail(request, p, form)
    form = ProposedItemForm(instance=p, club=request.club) if pending else None
    return _detail(request, p, form)


@club_admin_required
@require_POST
def proposed_item_approve(request, club_slug, pk):
    p = club_get_object_or_404(request, ProposedItem, pk=pk)
    form = ProposedItemForm(request.POST, instance=p, club=request.club)
    if p.status == ProposedItem.Status.PENDING and not form.is_valid():
        return _detail(request, p, form)
    detail = redirect("agent_access:proposed_item_detail", club_slug=club_slug, pk=pk)
    with transaction.atomic():
        try:
            locked = lock_pending(request.club, pk)
        except AlreadyDecided as exc:
            messages.info(request, exc.message)
            return detail
        form = ProposedItemForm(request.POST, instance=locked, club=request.club)
        if not form.is_valid():
            return _detail(request, locked, form)
        try:
            locked = approve_locked(
                request.club, form.save(commit=False), form.cleaned_data["tags"]
            )
        except ItemDecisionError as exc:
            transaction.set_rollback(True)
            if exc.field == "tags":
                form.add_error("tags", exc.message)
                return _detail(request, locked, form)
            flash_limit(request, exc.message)
            return detail
    messages.success(request, f"Approved. “{locked.name}” is now in the catalogue.")
    return detail


@club_admin_required
@require_POST
def proposed_item_reject(request, club_slug, pk):
    club_get_object_or_404(request, ProposedItem, pk=pk)
    try:
        with transaction.atomic():
            reject_item(request.club, pk)
    except AlreadyDecided as exc:
        messages.info(request, exc.message)
    else:
        messages.success(request, "Proposal rejected.")
    return redirect("agent_access:proposed_items", club_slug=club_slug)
