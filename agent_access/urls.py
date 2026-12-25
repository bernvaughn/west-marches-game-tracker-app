from django.urls import URLPattern, include, path

from accounts.plan_gate import plan_required

from . import (
    urls_batches,
    urls_bundles,
    urls_changes,
    urls_connections,
    urls_items,
    urls_reversal,
    views,
)
from .views import help as help_views

_gate = plan_required("agent_access", "Agent access")


def _gated(module):
    return [
        URLPattern(p.pattern, _gate(p.callback), p.default_args, p.name) for p in module.urlpatterns
    ]


app_name = "agent_access"
urlpatterns = [
    path("", _gate(views.index), name="index"),
    path("help/", _gate(help_views.help_page), name="help"),
    path("connections/", include(_gated(urls_connections))),
    path("batches/", include(_gated(urls_batches))),
    path("batches/", include(_gated(urls_reversal))),
    path("proposed-items/", include(_gated(urls_items))),
    path("proposed-changes/", include(_gated(urls_changes))),
    path("proposed-bundles/", include(_gated(urls_bundles))),
]
