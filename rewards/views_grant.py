from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.models import Message
from accounts.permissions import admin_or_gm_required
from accounts.scoping import club_queryset
from core.once import DUPLICATE_MESSAGE, DuplicateSubmit, use_once_token

from . import hooks_inbox, notices
from .forms_grant import GrantForm
from .grant import GrantError, grant_request, undo_grant, wrapup_hint
from .models import RewardGrant, RewardRequest


def _load(request, pk):
    queryset = (
        club_queryset(request, RewardRequest)
        .select_related("message__sender__user", "character", "session")
        .prefetch_related("lines__item")
    )
    return get_object_or_404(queryset, pk=pk)


def _context(request, reward_request, **extra):
    return {
        "club": request.club,
        "rr": reward_request,
        "character": reward_request.character,
        "asker": reward_request.message.sender.user,
        "session_label": notices.session_label(reward_request),
        "inbox_url": hooks_inbox.back_url(request)
        or reverse("accounts:message_inbox", args=[request.club.slug])
        + "?status=open&kind=reward_request",
        **extra,
    }


@admin_or_gm_required
def grant(request, club_slug, pk):
    """The pre-filled sheet for an open request, or the grant once it is answered."""
    reward_request = _load(request, pk)
    sheet_url = request.path
    if reward_request.message.status != Message.Status.OPEN:
        active = (
            reward_request.grants.filter(undone_at__isnull=True)
            .select_related("created_by")
            .prefetch_related("ledger_entries__lines__item", "point_entries")
            .first()
        )
        points = sum(e.delta for e in active.point_entries.all()) if active else 0
        return render(
            request,
            "rewards/grant.html",
            _context(request, reward_request, active=active, points=points, decided=True),
        )

    form = GrantForm(
        request.POST if request.method == "POST" else None,
        reward_request=reward_request,
        club=request.club,
    )
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                use_once_token(request)
                grant_request(reward_request, by=request.user, **form.grant_kwargs())
        except DuplicateSubmit:
            messages.info(request, DUPLICATE_MESSAGE)
            return redirect(sheet_url)
        except GrantError as exc:
            form.add_error(None, str(exc))
        else:
            messages.success(request, f"Granted to {reward_request.character.name}.")
            return redirect(sheet_url)
    for name, hint in wrapup_hint(reward_request).items():
        if hint and name in form.fields:
            form.fields[name].help_text = hint
    return render(
        request,
        "rewards/grant.html",
        _context(request, reward_request, form=form, formset=form.formset, decided=False),
    )


@admin_or_gm_required
@require_POST
def grant_undo(request, club_slug, pk):
    grant_obj = get_object_or_404(club_queryset(request, RewardGrant), pk=pk)
    sheet_url = reverse("rewards:grant", args=[club_slug, grant_obj.request_id])
    try:
        with transaction.atomic():
            use_once_token(request)
            undo_grant(grant_obj, request.user)
    except DuplicateSubmit:
        messages.info(request, DUPLICATE_MESSAGE)
    except GrantError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Grant undone. The request is open again.")
    return redirect(sheet_url)
