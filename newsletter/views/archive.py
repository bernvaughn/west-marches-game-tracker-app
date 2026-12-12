"""Archive stub view: members only."""

from accounts.permissions import club_member_required

from ._stub import not_built

archive = club_member_required(not_built)
