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

from play_sessions.core import club_day, to_club_local

from .. import invites, join_sheet, poster
from ..features import feature_enabled
from ..htmx import htmx_or_redirect
from ..models import ClubInviteLink, ClubPosterSettings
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


class JoinSheetForm(forms.Form):
    tagline = forms.CharField(
        label="Your line",
        max_length=120,
        required=False,
        help_text=(
            "One line under the club name. For example: "
            "Play Dungeons & Dragons with us. New players welcome."
        ),
    )
    stats = forms.MultipleChoiceField(
        label="Club numbers on the sheet",
        required=False,
        choices=[(s.key, s.label) for s in poster.STATS],
        widget=forms.CheckboxSelectMultiple,
    )

    def __init__(self, *args, club, today, **kwargs):
        super().__init__(*args, **kwargs)
        self.slots = []
        for slot, label in _SLOT_LABELS:
            if not feature_enabled(club, slot):
                continue
            rows = join_sheet.live_examples(club, slot, today)
            choices = [(join_sheet.AUTO, "Let the site pick")]
            choices += [(str(pk), name) for pk, name in rows]
            choices.append((join_sheet.HIDE, "Leave this part out"))
            self.fields[slot] = forms.ChoiceField(label=label, choices=choices, required=False)
            self.slots.append(slot)
            saved = join_sheet.choice(club, slot)
            saved = str(saved)
            self.initial.setdefault(
                slot, saved if saved in {c[0] for c in choices} else join_sheet.AUTO
            )


_SLOT_LABELS = (
    ("downtime", "Small adventure to name"),
    ("quests", "Quest to name"),
    ("shops", "Shop to name"),
)


def _examples_from(form):
    out = {}
    for slot in form.slots:
        value = form.cleaned_data.get(slot) or join_sheet.AUTO
        out[slot] = int(value) if value.isdigit() else value
    return out


@club_admin_required
@require_http_methods(["GET", "POST"])
def link_poster(request, club_slug, pk):
    link = club_get_object_or_404(request, ClubInviteLink, pk=pk)
    if not link.is_live():
        raise Http404
    club = request.club
    now = timezone.now()
    today = club_day(club, now)
    if request.method == "POST":
        data = request.POST.copy()
        data.setlist("stats", [k for k in data.getlist("stats") if k in poster.STAT_KEYS])
        form = JoinSheetForm(data, club=club, today=today)
        if form.is_valid():
            # Slots that are off or missing from the form keep their saved choice.
            saved = {
                slot: join_sheet.choice(club, slot)
                for slot in join_sheet.SLOTS
                if slot not in form.slots
            }
            join_sheet.save_choices(
                club,
                tagline=form.cleaned_data["tagline"],
                examples={**saved, **_examples_from(form)},
            )
            poster.save_keys(club, form.cleaned_data["stats"])
            messages.success(request, "Join sheet saved.")
            return redirect("invites:link_poster", club_slug=club.slug, pk=link.pk)
    else:
        row = ClubPosterSettings.objects.filter(club=club).first()
        form = JoinSheetForm(
            initial={
                "tagline": row.tagline if row else "",
                "stats": poster.chosen_keys(club),
            },
            club=club,
            today=today,
        )
    sheet = join_sheet.build(club, link, now)
    example_warnings = []
    for cell in sheet.cells:
        if end := cell.ends_before_game:
            example_warnings.append(
                f"{cell.example} ends on {end:%B} {end.day}, {end.year}, before the next game."
            )
    chosen = poster.chosen_keys(club)
    warning = None
    if sheet.link_expires_first:
        ends = to_club_local(club, link.expires_at)
        game = to_club_local(club, sheet.next_game.starts_at)
        warning = (
            f"This link stops working on {ends:%B} {ends.day}, {ends.year}. "
            f"The next game is on {game:%B} {game.day}, {game.year}. "
            "Make a new link before you print."
        )
    name = club.name
    return render(
        request,
        "accounts/invites/poster.html",
        {
            "link": link,
            "join_url": _join_url(request, link),
            "form": form,
            "sheet": sheet,
            "warning": warning,
            "example_warnings": example_warnings,
            "numbers": poster.poster_numbers(club, chosen),
            "as_of": today,
            "long_name": len(name) > 28,
        },
    )
