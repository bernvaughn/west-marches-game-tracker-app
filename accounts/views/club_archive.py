"""Archive and restore a club (owner or site admin)."""

from datetime import timedelta

from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import Club
from accounts.permissions import _club_check


def can_manage_archive(user, club):
    return bool(user.is_authenticated and (user.is_superuser or club.owner_id == user.id))


_owner_or_site_admin = _club_check(lambda r: can_manage_archive(r.user, r.club))


@_owner_or_site_admin
def club_archive(request, club_slug):
    club = request.club
    if request.method == "POST":
        Club.objects.filter(pk=club.pk, archived_at__isnull=True).update(archived_at=timezone.now())
        messages.success(request, "The club is archived.")
        return redirect("home")
    from config import plans

    delete_date = timezone.now() + timedelta(days=plans.ARCHIVE_DAYS)
    return render(
        request,
        "accounts/clubs/archive_confirm.html",
        {"delete_date": delete_date, "archive_days": plans.ARCHIVE_DAYS},
    )


@_owner_or_site_admin
@require_POST
def club_restore(request, club_slug):
    club = request.club
    if not club.is_archived:
        return redirect("club_home", club_slug=club.slug)
    if timezone.now() >= club.delete_on:
        messages.error(request, "The delete date has passed. This club can no longer be restored.")
        return redirect("home")
    Club.objects.filter(pk=club.pk).update(archived_at=None)
    messages.success(request, "The club is restored.")
    return redirect("club_home", club_slug=club.slug)
