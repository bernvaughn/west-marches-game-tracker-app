"""Viewer context for stats cards (U174).

Determines whether the current viewer can see amounts (coins, item values)
and whether they count as staff (game master or club admin).
"""

from dataclasses import dataclass

from django.http import HttpRequest

from accounts.apps import is_gm_or_admin


@dataclass(frozen=True, slots=True)
class Viewer:
    """Frozen context describing what the current viewer can see.

    Attributes:
        sees_amounts: True for superuser, game master, club admin. False for plain players.
        is_staff: Same as sees_amounts; kept for symmetry with card audience checks.
    """

    sees_amounts: bool
    is_staff: bool


def request_viewer(request: HttpRequest) -> Viewer:
    """Build a Viewer from the request.

    A superuser, game master, or club admin sees amounts and counts as staff.
    A plain club member does not.
    """
    is_staff = request.user.is_superuser or is_gm_or_admin(request)
    return Viewer(sees_amounts=is_staff, is_staff=is_staff)
