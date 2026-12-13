"""Publish/correct stub views: GM or admin only."""

from accounts.permissions import admin_or_gm_required

from ._stub import not_built

publish = admin_or_gm_required(not_built)
correct = admin_or_gm_required(not_built)
