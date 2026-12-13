"""Post-issue edit stub view: GM or admin only."""

from accounts.permissions import admin_or_gm_required

from ._stub import not_built

post_edit = admin_or_gm_required(not_built)
