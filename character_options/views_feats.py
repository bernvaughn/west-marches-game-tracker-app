"""Admin views for club feats."""

from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from character_options import effects, rules
from character_options import views_content as content
from character_options.forms_content import FeatForm
from character_options.models import Feat
from character_options.views import option_admin_required


def _feat(club, pk):
    return get_object_or_404(Feat.objects.for_club(club), pk=pk)


def _list_url(club):
    return reverse("character_options:feat_list", args=[club.slug])


@option_admin_required
def feat_list(request, club):
    """List the club's feats, optionally filtered by ``?category=``."""
    category = request.GET.get("category")
    if category not in rules.FEAT_CATEGORY_KEYS:
        category = ""
    qs = Feat.objects.for_club(club).order_by("sort_order", "name")
    if category:
        qs = qs.filter(category=category)
    rows = list(qs)
    for row in rows:
        row.effect_texts = [effects.describe(e) for e in row.effects]
    ctx = {
        "club": club,
        "rows": rows,
        "kind_obj": content.FEAT_KIND,
        "category": category,
        "categories": rules.FEAT_CATEGORIES,
        "category_labels": dict(rules.FEAT_CATEGORIES),
        **content.srd_context(rows),
    }
    return render(request, "character_options/feat_list.html", ctx)


@option_admin_required
def feat_create(request, club):
    """Add a feat (modal or page)."""
    return content.form_view(
        request,
        club,
        form_class=FeatForm,
        form_kwargs={"club": club},
        instance=None,
        kind_obj=content.FEAT_KIND,
        list_url=_list_url(club),
    )


@option_admin_required
def feat_edit(request, club, pk):
    """Edit a feat (modal or page)."""
    return content.form_view(
        request,
        club,
        form_class=FeatForm,
        form_kwargs={"club": club},
        instance=_feat(club, pk),
        kind_obj=content.FEAT_KIND,
        list_url=_list_url(club),
    )


@option_admin_required
@require_POST
def feat_archive(request, club, pk):
    return content.set_active(request, _feat(club, pk), content.FEAT_KIND, _list_url(club), False)


@option_admin_required
@require_POST
def feat_restore(request, club, pk):
    return content.set_active(request, _feat(club, pk), content.FEAT_KIND, _list_url(club), True)


@option_admin_required
def feat_delete(request, club, pk):
    """Confirm and delete an unused feat."""
    feat = _feat(club, pk)
    return content.delete_view(
        request,
        club,
        feat,
        kind_obj=content.FEAT_KIND,
        list_url=_list_url(club),
        confirm_url=reverse("character_options:feat_delete", args=[club.slug, feat.pk]),
    )


@option_admin_required
@require_POST
def feat_move(request, club, pk):
    """Move a feat up or down in the club's order."""
    return content.move_view(request, _feat(club, pk), _list_url(club))
