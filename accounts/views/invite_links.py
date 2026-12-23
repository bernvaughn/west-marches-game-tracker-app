"""Invite links and QR codes for club admins (story U555)."""

import io

import segno
from django import forms
from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.views.decorators.http import require_http_methods, require_POST

from play_sessions.core import to_club_local

from .. import invites, poster
from ..htmx import htmx_or_redirect
from ..models import ClubInviteLink
from ..permissions import club_admin_required
from ..scoping import club_get_object_or_404, club_queryset


class InviteLinkForm(forms.Form):
    label = forms.CharField(
        max_length=100,
        required=False,
        help_text="Optional. Only you see it, for example “Spring flyer”.",
    )
    days = forms.TypedChoiceField(
        label="Works for",
        coerce=int,
        choices=[(d, "1 day" if d == 1 else f"{d} days") for d in invites.LINK_DAYS],
        initial=invites.DEFAULT_LINK_DAYS,
        widget=forms.Select,
    )
    auto_approve = forms.BooleanField(
        required=False,
        label="Approve people who join with this link automatically",
        help_text=(
            "They become a player as soon as they confirm their email. "
            "If your plan is full, you approve them yourself."
        ),
    )


def _state(link):
    if link.disabled_at is not None:
        return "off"
    return "live" if link.is_live() else "expired"


def _join_url(request, link):
    return request.build_absolute_uri(reverse("join", args=[link.token]))


@club_admin_required
@require_http_methods(["GET", "POST"])
def links(request, club_slug):
    enabled = invites.links_enabled()
    form = None
    if enabled:
        form = InviteLinkForm(request.POST or None)
        if request.method == "POST" and form.is_valid():
            try:
                invites.create_link(
                    request.club,
                    created_by=request.user,
                    days=form.cleaned_data["days"],
                    label=form.cleaned_data["label"],
                    auto_approve=form.cleaned_data["auto_approve"],
                )
            except invites.InviteError as exc:
                form.add_error(None, str(exc))
            else:
                messages.success(request, "Invite link made.")
                return redirect("invites:links", club_slug=request.club.slug)
    elif request.method == "POST":
        messages.info(request, "Invite links are off in the demo.")
        return redirect("invites:links", club_slug=request.club.slug)
    rows = list(club_queryset(request, ClubInviteLink).select_related("created_by"))
    for link in rows:
        link.state = _state(link)
        link.join_url = _join_url(request, link)
    return render(
        request,
        "accounts/invites/links.html",
        {"form": form, "links_enabled": enabled, "links": rows},
    )


@club_admin_required
@require_POST
def link_off(request, club_slug, pk):
    link = club_get_object_or_404(request, ClubInviteLink, pk=pk)
    invites.disable_link(link)
    messages.success(request, "Invite link switched off.")
    return htmx_or_redirect(request, reverse("invites:links", args=[request.club.slug]))


@club_admin_required
@require_POST
def link_auto(request, club_slug, pk):
    link = club_get_object_or_404(request, ClubInviteLink, pk=pk)
    on = request.POST.get("on") == "1"
    invites.set_auto_approve(link, on)
    messages.success(
        request,
        "This link now approves people automatically."
        if on
        else "An admin approves people who use this link.",
    )
    return htmx_or_redirect(request, reverse("invites:links", args=[request.club.slug]))


@club_admin_required
@require_http_methods(["GET"])
def link_qr(request, club_slug, pk):
    link = club_get_object_or_404(request, ClubInviteLink, pk=pk)
    if not link.is_live():
        raise Http404
    buf = io.BytesIO()
    segno.make(_join_url(request, link)).save(
        buf, kind="svg", scale=5, dark="#000", light="#fff", border=2, xmldecl=False
    )
    svg = buf.getvalue()
    response = HttpResponse(svg, content_type="image/svg+xml")
    add_never_cache_headers(response)
    return response


class PosterStatsForm(forms.Form):
    stats = forms.MultipleChoiceField(
        label="Numbers on the poster",
        required=False,
        choices=[(s.key, s.label) for s in poster.STATS],
        widget=forms.CheckboxSelectMultiple,
    )


@club_admin_required
@require_http_methods(["GET", "POST"])
def link_poster(request, club_slug, pk):
    link = club_get_object_or_404(request, ClubInviteLink, pk=pk)
    if not link.is_live():
        raise Http404
    club = request.club
    if request.method == "POST":
        known = [k for k in request.POST.getlist("stats") if k in poster.STAT_KEYS]
        form = PosterStatsForm({"stats": known})
        if form.is_valid():
            poster.save_keys(club, form.cleaned_data["stats"])
            messages.success(request, "Poster numbers saved.")
            return redirect("invites:link_poster", club_slug=club.slug, pk=link.pk)
    else:
        form = PosterStatsForm(initial={"stats": poster.chosen_keys(club)})
    chosen = poster.chosen_keys(club)
    return render(
        request,
        "accounts/invites/poster.html",
        {
            "link": link,
            "join_url": _join_url(request, link),
            "form": form,
            "numbers": poster.poster_numbers(club, chosen),
            "as_of": to_club_local(club, timezone.now()).date(),
        },
    )
