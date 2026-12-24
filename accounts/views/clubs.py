from functools import partial

from django.db import transaction
from django.db.models import Count, Exists, OuterRef
from django.shortcuts import render

from mail.club_welcome import queue_club_welcome
from mail.models import ClubMailSettings
from mail.sign_in_links import email_unavailable, site_email_off
from sandbox.models import DemoSandbox

from ..club_seeding import seed_new_club
from ..forms.clubs import ClubCreateForm
from ..models import Club, User
from ..passwords import get_or_create_member
from ..permissions import site_admin_required
from ..plan_limits import LimitReached, require_club_room
from ..starter_content import seed_starter_content


@site_admin_required
def club_list(request):
    clubs = (
        Club.objects.select_related("owner")
        .annotate(
            member_count=Count("memberships", distinct=True),
            is_sandbox=Exists(DemoSandbox.objects.filter(club=OuterRef("pk"))),
        )
        .order_by("name")
    )
    return render(request, "accounts/clubs/list.html", {"clubs": clubs})


def _limit_response(request, form, exc):
    return render(request, "accounts/clubs/new.html", {"form": form, "limit_message": exc.message})


@site_admin_required
def club_new(request):
    form = ClubCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        existing = User.objects.filter(email__iexact=data["admin_email"]).first()
        owner = form.owner_user or existing
        if owner is not None:
            try:
                require_club_room(owner)
            except LimitReached as exc:
                return _limit_response(request, form, exc)
        if existing and not data["confirm_existing"]:
            # Tell the site admin first. Resubmitting the same form confirms it.
            posted = request.POST.copy()
            posted["confirm_existing"] = "1"
            form = ClubCreateForm(posted)
            return render(
                request,
                "accounts/clubs/new.html",
                {"form": form, "existing_user": existing},
            )
        email_off = email_unavailable(data["admin_email"])
        try:
            with transaction.atomic():
                if owner is not None:
                    # Lock the owner row so two tabs cannot both pass the limit.
                    locked = User.objects.select_for_update().get(pk=owner.pk)
                    require_club_room(locked)
                club = Club.objects.create(
                    name=data["name"], slug=data["slug"], timezone=data["timezone"]
                )
                seed_new_club(club)
                contact_email = data.get("contact_email", "").strip().lower()
                ClubMailSettings.objects.create(club=club, contact_email=contact_email)
                membership, temp = get_or_create_member(
                    club,
                    data["admin_email"],
                    data["admin_display_name"],
                    is_club_admin=True,
                )
                club.owner = owner or membership.user
                club.save(update_fields=["owner"])
                seed_starter_content(club)
                user = membership.user
                if temp is not None:
                    send_link = data["sign_in"] == "link" and not email_off
                else:
                    send_link = False
                if temp is None or send_link:
                    transaction.on_commit(
                        partial(
                            queue_club_welcome,
                            request,
                            user,
                            club,
                            request.user,
                            with_link=send_link,
                        )
                    )
        except LimitReached as exc:
            return _limit_response(request, form, exc)
        context = {"club": club, "membership": membership}
        if temp is None:
            if not email_off:
                context["emailed_to"] = membership.user.email
        elif send_link:
            context["emailed_link_to"] = membership.user.email
        else:
            context["temp_password"] = temp
            context["temp_user"] = membership.user
            if data["sign_in"] == "link":
                if site_email_off():
                    context["no_email_reason"] = (
                        "Email is off for this site, so here is a temporary password instead."
                    )
                else:
                    context["no_email_reason"] = (
                        "This address does not take email from us, "
                        "so here is a temporary password instead."
                    )
        response = render(request, "accounts/clubs/created.html", context)
        response["Cache-Control"] = "no-store"
        return response
    return render(request, "accounts/clubs/new.html", {"form": form})
