import datetime

from django import forms
from django.shortcuts import render
from django.template.loader import render_to_string
from django.utils.csp import CSP
from django.utils.safestring import mark_safe
from django.views.decorators.csp import csp_override

from config.csp import csp_with
from core.sorting import sort_from_request
from ledger.coins import CoinsField

from ..design_tokens import token_groups
from ..passwords import password_rules
from ..permissions import site_admin_required

_DECK_SAMPLE = [
    ("done", "Fighting Style"),
    ("done", "Weapon Mastery"),
    ("now", "Skills"),
    ("aside", "Second Wind"),
    ("todo", "Feat"),
    ("todo", "Tool"),
    ("todo", "Language"),
    ("todo", "Subclass"),
    ("todo", "Spells"),
]


class DemoForm(forms.Form):
    name = forms.CharField(help_text="Shown on the character sheet.")
    level = forms.IntegerField(min_value=1, max_value=20, initial=3, required=False)
    notes = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), required=False)
    roles = forms.MultipleChoiceField(
        choices=[("fighter", "Fighter"), ("mage", "Mage"), ("thief", "Thief")],
        widget=forms.CheckboxSelectMultiple,
        required=False,
        help_text="Pick any that apply.",
    )
    agree = forms.BooleanField(label="I have read the house rules")


class CoinDemoForm(forms.Form):
    price = CoinsField(required=False, initial=5025)


def _demo_rules():
    """Sample rules: the first is met, the second is not met, the rest show text only."""
    rules = password_rules()[0][:4]
    rules[0]["met"] = True
    rules[1]["met"] = False
    return rules


def _demoted_sample(template, context):
    """Render a header sample without a request (no flash is consumed) and
    demote its h1 to an h2 styled as h1, so the page keeps a single h1."""
    html = render_to_string(template, context)
    html = html.replace("<h1>", '<h2 class="h1 m-0">').replace("</h1>", "</h2>")
    return mark_safe(html)


@site_admin_required
@csp_override(csp_with("style-src-attr", CSP.UNSAFE_INLINE))
def design_reference(request):
    form = DemoForm(
        {"name": "", "level": 3, "agree": ""}
    )  # bound with an empty required name: shows an error
    panel_samples = {
        "a": "Character overview",
        "b": "Abilities and skills",
        "c": "Inventory and equipment",
    }
    active_panel = request.GET.get("tab")
    if active_panel not in panel_samples:
        active_panel = "a"
    panel_tabs = []
    for key, label in panel_samples.items():
        query = request.GET.copy()
        query.pop("tab", None)
        if key != "a":
            query["tab"] = key
        search = f"?{query.urlencode()}" if query else ""
        panel_tabs.append(
            {
                "key": key,
                "label": label,
                "url": f"{request.path}{search}#component-tabs",
                "active": key == active_panel,
            }
        )
    context = {
        "groups": token_groups(),
        "panel_tabs": panel_tabs,
        "coin_form": CoinDemoForm(),
        "demo_rules": _demo_rules(),
        "sample_date": datetime.date(2026, 11, 13),
        "form": form,
        "characters": ["Alice the Bold", "Bram Stonefoot", "Cinder"],
        "coin_values": [5, 120, 1250, 25000],
        "sample_traits": [
            {"name": "Red", "color": "red"},
            {"name": "Orange", "color": "orange"},
            {"name": "Gold", "color": "gold"},
            {"name": "Green", "color": "green"},
            {"name": "Teal", "color": "teal"},
            {"name": "Blue", "color": "blue"},
            {"name": "Purple", "color": "purple"},
            {"name": "Pink", "color": "pink"},
        ],
        "banner_colors": ["parchment", "forest", "ember", "ocean", "violet", "slate"],
        "badge_statuses": ["success", "warning", "danger", "info", "neutral"],
        "status_values": [
            "pending",
            "open",
            "requested",
            "accepted",
            "full",
            "approved",
            "confirmed",
            "completed",
            "handled",
            "live",
            "declined",
            "reversed",
            "upcoming",
            "discarded",
        ],
        "dl_items": [("Class", "Fighter"), ("Level", 3), ("Home", "Rivermouth")],
        "breadcrumbs": [{"url": "/", "label": "Home"}, {"url": "", "label": "Design system"}],
        "secondary": [{"url": "#", "label": "Export"}],
        "page_header_sample": _demoted_sample(
            "accounts/design/_sample_page_header.html",
            {"secondary": [{"url": "#", "label": "Export"}]},
        ),
        "page_header_pair_sample": _demoted_sample(
            "accounts/design/_sample_page_header_pair.html", {}
        ),
        "sample_tabs": [
            {"label": "Add by email", "url": "#", "active": True},
            {"label": "Links", "url": "#", "active": False},
            {"label": "Waiting", "url": "#", "active": False, "count": 2},
        ],
        "sample_sort": sort_from_request(
            request, {"name": "name", "level": "level", "coins": "coins"}, "name"
        ),
        "sample_deck": {"segments": [{"state": s, "label": n} for s, n in _DECK_SAMPLE]},
        "sprite_icons": [
            "plus-lg",
            "inbox",
            "box-arrow-right",
            "check-circle-fill",
            "exclamation-triangle-fill",
            "x-octagon-fill",
            "info-circle-fill",
            "palette",
        ],
    }
    return render(request, "accounts/design/reference.html", context)
