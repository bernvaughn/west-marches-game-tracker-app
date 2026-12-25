import re

from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from accounts.htmx import hx_response, is_htmx, render_modal_or_page
from accounts.models import Message
from accounts.permissions import admin_or_gm_required
from accounts.scoping import club_queryset

from . import hooks_inbox, notices
from .decline import NOTE_MAX, DeclineError, decline_request
from .models import RewardRequest

DONE_TEXT = "Request declined. The player got your note."
_FILTERS = {"open", "handled", "closed", "all"}
_KIND = re.compile(r"^[a-z_]+$")


class DeclineForm(forms.Form):
    note = forms.CharField(
        label="Note for the player",
        help_text="The player sees this note.",
        max_length=NOTE_MAX,
        strip=True,
        widget=forms.Textarea(attrs={"rows": 4}),
    )


def _back(data):
    status = data.get("filter", "")
    kind = data.get("kind", "")
    return (
        status if status in _FILTERS else "open",
        kind if _KIND.match(kind) else "all",
    )


@admin_or_gm_required
@require_http_methods(["GET", "POST"])
def decline(request, club_slug, pk):
    reward_request = get_object_or_404(
        club_queryset(request, RewardRequest).select_related(
            "message__sender__user", "character", "session"
        ),
        pk=pk,
    )
    data = request.POST if request.method == "POST" else request.GET
    status, kind = _back(data)
    inbox_url = hooks_inbox.back_url(request) or (
        f"{reverse('accounts:message_inbox', args=[club_slug])}?status={status}&kind={kind}"
    )
    form = DeclineForm(request.POST if request.method == "POST" else None)
    code = 200
    if request.method == "POST":
        code = 400
        if form.is_valid():
            try:
                decline_request(reward_request, by=request.user, note=form.cleaned_data["note"])
            except DeclineError as error:
                form.add_error(None, str(error))
            else:
                if is_htmx(request):
                    return hx_response(
                        trigger={
                            "appModalClose": True,
                            "inboxChanged": True,
                            "toast": {"message": DONE_TEXT, "type": "success"},
                        }
                    )
                messages.success(request, DONE_TEXT)
                return redirect(inbox_url)
    context = {
        "reward_request": reward_request,
        "form": form,
        "decided": reward_request.message.status != Message.Status.OPEN,
        "session_label": notices.session_label(reward_request),
        "filter": status,
        "kind": kind,
        "inbox_url": inbox_url,
        "decline_url": reverse("rewards:decline", args=[club_slug, pk]),
    }
    return render_modal_or_page(
        request,
        "rewards/decline/_modal.html",
        "rewards/decline/page.html",
        context,
        status=code,
    )
