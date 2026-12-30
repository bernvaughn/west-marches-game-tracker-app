from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from core.request_memo import memo

from .models import Membership


def membership_in(user, club_id):
    """Return the user's current membership in a club, read once per request."""
    if not user.is_authenticated or club_id is None:
        return None
    return memo(
        ("membership", user.pk, club_id),
        lambda: Membership.objects.current().filter(user=user, club_id=club_id).first(),
    )


def _membership(user, club):
    return membership_in(user, None if club is None else club.pk)


def is_club_admin(user, club):
    if user.is_superuser:
        return True
    m = _membership(user, club)
    return bool(m and m.is_club_admin)


def is_game_master(user, club):
    if user.is_superuser:
        return True
    m = _membership(user, club)
    return bool(m and m.is_game_master)


def can_view_inventory(user, character):
    """Owner, a GM or admin of the character's club, or a site admin."""
    if not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    club = character.club
    m = _membership(user, club)
    if m is None:
        return False
    return character.owner_id == m.id or m.is_game_master or m.is_club_admin


def can_see_email(user, club):
    """Only club admins (and site admins) see member emails."""
    return is_club_admin(user, club)


def can_see_gm_details(user, club):
    """Game masters, club admins, and site admins see GM-only details."""
    if user.is_superuser:
        return True
    m = _membership(user, club)
    return bool(m and (m.is_game_master or m.is_club_admin))


def can_reset_password(actor, target):
    """Site admins can reset anyone. Club admins must manage all of a non-staff user's clubs."""
    if not actor.is_authenticated:
        return False
    if actor.is_superuser:
        return True
    if target.is_superuser or target.is_staff:
        return False
    target_clubs = set(
        Membership.objects.current().filter(user=target).values_list("club_id", flat=True)
    )
    if not target_clubs:
        return False
    admin_clubs = set(
        Membership.objects.current()
        .filter(user=actor, is_club_admin=True)
        .values_list("club_id", flat=True)
    )
    return target_clubs <= admin_clubs


RESET_TEMPORARY = "temporary"
RESET_EMAIL = "email"


def password_reset_mode(actor, target):
    """How the actor may reset the target: "temporary", "email" or None."""
    if not can_reset_password(actor, target):
        return None
    if actor.is_superuser or target.must_change_password:
        return RESET_TEMPORARY
    return RESET_EMAIL


REFUSAL_CLUB_ADMIN = "club_admin_only"
REFUSAL_GAME_MASTER = "game_master_only"
REFUSAL_GM_OR_ADMIN = "gm_or_admin_only"


def _club_check(predicate, code=None):
    """Build a decorator. ``code`` tells templates/403.html which sentence to print."""

    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            club = getattr(request, "club", None)
            if club is None or not predicate(request):
                raise PermissionDenied(code) if code else PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


def _is_member(request):
    return request.user.is_superuser or request.membership is not None


club_member_required = _club_check(_is_member)
club_admin_required = _club_check(lambda r: is_club_admin(r.user, r.club), REFUSAL_CLUB_ADMIN)
game_master_required = _club_check(lambda r: is_game_master(r.user, r.club), REFUSAL_GAME_MASTER)
admin_or_gm_required = _club_check(
    lambda r: is_club_admin(r.user, r.club) or is_game_master(r.user, r.club),
    REFUSAL_GM_OR_ADMIN,
)


def site_admin_required(view):
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper
