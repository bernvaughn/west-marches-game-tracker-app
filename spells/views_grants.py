"""Club admin actions for spells granted by subclass features."""

from django.contrib import messages
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from character_options.models import OptionFeature
from character_options.views import option_admin_required
from character_options.views_features import render_feature_edit
from spells.forms import DUPLICATE_GRANT, FeatureSpellForm


def _subclass_feature(club, feature_pk):
    return get_object_or_404(
        OptionFeature.objects.for_club(club), pk=feature_pk, subclass__isnull=False
    )


def _redirect_to_grants(club, feature):
    url = reverse(
        "character_options:feature_edit",
        args=[club.slug, "subclasses", feature.subclass_id, feature.pk],
    )
    return redirect(url + "#feature-spells-section")


@option_admin_required
@require_POST
def grant_add(request, club, feature_pk):
    feature = _subclass_feature(club, feature_pk)
    form = FeatureSpellForm(request.POST, feature=feature)
    if form.is_valid():
        try:
            with transaction.atomic():
                grant = form.save()
        except IntegrityError:
            if not feature.spell_grants.filter(spell=form.cleaned_data["spell"]).exists():
                raise
            form.add_error("spell", DUPLICATE_GRANT)
        else:
            messages.success(request, f"{grant.spell.name} granted from class level {grant.level}.")
            return _redirect_to_grants(club, feature)
    return render_feature_edit(request, club, feature, grant_form=form, status=400)


@option_admin_required
@require_POST
def grant_remove(request, club, feature_pk, pk):
    feature = _subclass_feature(club, feature_pk)
    grant = get_object_or_404(feature.spell_grants.select_related("spell"), pk=pk)
    grant.delete()
    messages.success(request, f"{grant.spell.name} removed.")
    return _redirect_to_grants(club, feature)
