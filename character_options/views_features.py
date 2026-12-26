"""Admin views for the features of a species, class, subclass or background."""

from types import SimpleNamespace

from django.contrib import messages
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.htmx import is_htmx
from character_options import effects, feature_numbers, rules, services
from character_options import views_content as content
from character_options.forms_effects import is_hint_action
from character_options.forms_features import (
    FILL_TABLE_FIELD,
    FeatureForm,
    FeatureOptionForm,
    features_of,
    form_with_hint_action,
    form_with_starter,
    option_effects_formset,
)
from character_options.models import (
    Background,
    CharacterClass,
    FeatureOption,
    Species,
    Subclass,
)
from character_options.services import content_delete_blocker
from character_options.views import option_admin_required
from items.weapons import WEAPON_CATEGORIES
from spells import setup_checks
from spells.forms import FeatureSpellForm

FEATURE_KIND = SimpleNamespace(singular="Feature", plural="Features")

# URL slug: (model, singular label, list tab to highlight)
SOURCES = {
    "species": (Species, "Species", "species"),
    "classes": (CharacterClass, "Class", "classes"),
    "subclasses": (Subclass, "Subclass", "classes"),
    "backgrounds": (Background, "Background", "backgrounds"),
}


def _source(club, source_kind, source_pk):
    if source_kind not in SOURCES:
        raise Http404
    model = SOURCES[source_kind][0]
    return get_object_or_404(model.objects.for_club(club), pk=source_pk)


def _feature(club, source, pk):
    return get_object_or_404(features_of(club, source), pk=pk)


def _url(name, club, source_kind, source, *args):
    return reverse(
        f"character_options:feature_{name}", args=[club.slug, source_kind, source.pk, *args]
    )


def _back(club, source_kind, source):
    if source_kind == "subclasses":
        return reverse(
            "character_options:subclass_list", args=[club.slug, source.character_class_id]
        )
    return reverse("character_options:list", args=[club.slug, source_kind])


def _base_ctx(club, source_kind, source):
    _model, label, tab = SOURCES[source_kind]
    return {
        "club": club,
        "source": source,
        "source_kind": source_kind,
        "source_label": label,
        "active_tab": tab,
        "kind_obj": FEATURE_KIND,
        "list_url": _url("list", club, source_kind, source),
        "back_url": _back(club, source_kind, source),
    }


def _summary(feature, subclasses=None):
    parts = []
    if feature.grants_skills:
        parts.append("Skills: " + ", ".join(rules.skill_label(k) for k in feature.grants_skills))
    if feature.grants_saves:
        labels = dict(rules.SAVES)
        parts.append("Saves: " + ", ".join(labels.get(k, k) for k in feature.grants_saves))
    if feature.grants_tools:
        parts.append("Tools: " + ", ".join(rules.tool_label(k) for k in feature.grants_tools))
    if feature.choice_kind:
        kind = dict(rules.CHOICE_KINDS)[feature.choice_kind]
        if feature.choice_count_kind == "table":
            parts.append(f"Choose from the level table: {kind}")
        else:
            parts.append(f"Choose {feature.choice_count}: {kind}")
        if feature.choice_kind == "mastery" and feature.choice_from:
            labels = dict(WEAPON_CATEGORIES)
            categories = ", ".join(labels.get(key, key) for key in feature.choice_from)
            parts.append(f"Weapon categories: {categories}")
    if subclasses is not None:
        if subclasses:
            parts.append("Subclasses: " + ", ".join(s.name for s in subclasses))
        else:
            parts.append("No active subclass for this edition yet")
    parts.extend(effects.describe(e) for e in feature.effects)
    for text in (
        feature_numbers.uses_summary(feature),
        feature_numbers.table_summary(feature.level_table),
        feature_numbers.formulas_summary(feature.formulas),
    ):
        if text:
            parts.append(text)
    return parts


@option_admin_required
def feature_list(request, club, source_kind, source_pk):
    """List a source's features, grouped by level."""
    source = _source(club, source_kind, source_pk)
    rows = list(features_of(club, source).order_by("level", "sort_order", "name"))
    by_class = services.subclass_choices_by_class(club, rows)
    for row in rows:
        subs = (
            services.subclasses_for_feature(row, by_class)
            if row.choice_kind == "subclass"
            else None
        )
        row.summary = _summary(row, subs)
    warnings = [setup_checks.subclass_warning(source)] if source_kind == "subclasses" else []
    for row in rows:
        warnings.extend(setup_checks.column_warnings(row))
    ctx = {
        **_base_ctx(club, source_kind, source),
        "rows": rows,
        "setup_warnings": [w for w in warnings if w],
        **content.srd_context(rows),
    }
    return render(request, "character_options/feature_list.html", ctx)


def _carry_posted_values(opt, form):
    """Show the posted text in the editor after a hint action. Nothing saves."""
    for name in ("name", "description", "plain_line", "rule_label"):
        setattr(opt, name, form.data.get(name, getattr(opt, name)))
    opt.good_first_pick = "good_first_pick" in form.data


def _options_ctx(club, source_kind, source, feature, *, bound_option_form=None, **extra):
    options = list(feature.options.order_by("sort_order", "name"))
    for opt in options:
        opt.effect_texts = [effects.describe(e) for e in opt.effects]
        if bound_option_form is not None and bound_option_form.instance.pk == opt.pk:
            opt.effects_formset = bound_option_form.effects_formset
            if bound_option_form.carry_values:
                _carry_posted_values(opt, bound_option_form)
        else:
            opt.effects_formset = option_effects_formset(opt)
    return {
        **_base_ctx(club, source_kind, source),
        "feature": feature,
        "feature_options": options,
        "no_active_option": feature.choice_kind == "option"
        and not any(o.is_active for o in options),
        "add_form": FeatureOptionForm(feature=feature),
        **extra,
    }


def _feature_form_view(request, club, source_kind, source, instance):
    is_create = instance is None
    if request.method == "POST" and is_hint_action(request.POST):
        form = form_with_hint_action(request.POST, club=club, source=source, instance=instance)
    elif request.method == "POST" and FILL_TABLE_FIELD in request.POST:
        form = form_with_starter(request.POST, club=club, source=source, instance=instance)
    elif request.method == "POST":
        form = FeatureForm(request.POST, club=club, source=source, instance=instance)
        if form.is_valid():
            try:
                feature = form.save()
            except IntegrityError:
                form.add_error("name", "This source already has a feature with that name.")
            else:
                messages.success(request, f"Feature {'created' if is_create else 'updated'}.")
                if (
                    feature.choice_kind == "option"
                    and not feature.options.filter(is_active=True).exists()
                ):
                    messages.info(request, "Add the options now.")
                    return redirect(_url("edit", club, source_kind, source, feature.pk))
                return redirect(_url("list", club, source_kind, source))
    else:
        form = FeatureForm(club=club, source=source, instance=instance)
    ctx = _edit_ctx(club, source_kind, source, instance, form)
    return render(request, "character_options/feature_form.html", ctx)


def _edit_ctx(club, source_kind, source, instance, form, *, grant_form=None, **options_extra):
    is_create = instance is None
    ctx = {
        **_base_ctx(club, source_kind, source),
        "form": form,
        "is_create": is_create,
        "feature_form_url": (
            _url("create", club, source_kind, source)
            if is_create
            else _url("edit", club, source_kind, source, instance.pk)
        ),
        "feature": instance,
        "page_title": "New feature" if is_create else f"Edit {instance}",
        "choice_kinds": dict(rules.CHOICE_KINDS),
    }
    if instance is not None:
        warnings = []
        if instance.subclass_id is not None and setup_checks.is_casting(instance):
            warnings.append(setup_checks.subclass_warning(instance.subclass))
        warnings.extend(setup_checks.column_warnings(instance))
        ctx["setup_warnings"] = [w for w in warnings if w]
        ctx.update(_options_ctx(club, source_kind, source, instance, **options_extra))
        if source_kind in {"species", "subclasses"}:
            ctx["spell_grants"] = instance.spell_grants.select_related("spell", "option")
            ctx["grant_form"] = (
                FeatureSpellForm(feature=instance) if grant_form is None else grant_form
            )
    return ctx


def render_feature_edit(request, club, feature, *, grant_form, status):
    source_kind, source = (
        ("species", feature.species)
        if feature.species_id is not None
        else ("subclasses", feature.subclass)
    )
    form = FeatureForm(club=club, source=source, instance=feature)
    ctx = _edit_ctx(club, source_kind, source, feature, form, grant_form=grant_form)
    return render(request, "character_options/feature_form.html", ctx, status=status)


@option_admin_required
def feature_create(request, club, source_kind, source_pk):
    source = _source(club, source_kind, source_pk)
    return _feature_form_view(request, club, source_kind, source, None)


@option_admin_required
def feature_edit(request, club, source_kind, source_pk, pk):
    source = _source(club, source_kind, source_pk)
    return _feature_form_view(request, club, source_kind, source, _feature(club, source, pk))


@option_admin_required
@require_POST
def feature_archive(request, club, source_kind, source_pk, pk):
    source = _source(club, source_kind, source_pk)
    feature = _feature(club, source, pk)
    return content.set_active(
        request, feature, FEATURE_KIND, _url("list", club, source_kind, source), False
    )


@option_admin_required
@require_POST
def feature_restore(request, club, source_kind, source_pk, pk):
    source = _source(club, source_kind, source_pk)
    feature = _feature(club, source, pk)
    list_url = _url("list", club, source_kind, source)
    fields = {
        "name": feature.name,
        "level": feature.level,
        "choice_kind": feature.choice_kind,
        "choice_count": feature.choice_count,
        "choice_from": feature.choice_from,
        "grants_skills": feature.grants_skills,
        "grants_saves": feature.grants_saves,
        "grants_tools": feature.grants_tools,
        "uses_kind": feature.uses_kind,
        "uses_count": feature.uses_count,
        "uses_ability": feature.uses_ability,
        "recharge": feature.recharge,
        "level_table": feature.level_table,
        "is_active": True,
    }
    errors = rules.validate_feature(club, source, fields, instance=feature)
    if errors:
        messages.error(request, " ".join(errors.values()))
        return redirect(list_url)
    return content.set_active(request, feature, FEATURE_KIND, list_url, True)


@option_admin_required
def feature_delete(request, club, source_kind, source_pk, pk):
    source = _source(club, source_kind, source_pk)
    feature = _feature(club, source, pk)
    return content.delete_view(
        request,
        club,
        feature,
        kind_obj=FEATURE_KIND,
        list_url=_url("list", club, source_kind, source),
        confirm_url=_url("delete", club, source_kind, source, feature.pk),
    )


@option_admin_required
@require_POST
def feature_move(request, club, source_kind, source_pk, pk):
    """Move a feature up or down within its level."""
    source = _source(club, source_kind, source_pk)
    feature = _feature(club, source, pk)
    same_level = features_of(club, source).filter(level=feature.level)
    return content.move_view(
        request, feature, _url("list", club, source_kind, source), queryset=same_level
    )


# --- Options of a feature -------------------------------------------------


def _options_response(request, club, source_kind, source, feature, status=200, **extra):
    """Return the options partial over htmx, else go back to the edit page."""
    if is_htmx(request):
        ctx = _options_ctx(club, source_kind, source, feature, **extra)
        return render(request, "character_options/_feature_options.html", ctx, status=status)
    edit_url = _url("edit", club, source_kind, source, feature.pk)
    for message in extra.get("error_messages", []):
        messages.error(request, message)
    return redirect(edit_url)


def _option(feature, opt_pk):
    return get_object_or_404(FeatureOption, feature=feature, pk=opt_pk)


def _form_errors(form):
    return [f"{msg}" for errs in form.errors.values() for msg in errs]


@option_admin_required
@require_POST
def option_add(request, club, source_kind, source_pk, pk):
    source = _source(club, source_kind, source_pk)
    feature = _feature(club, source, pk)
    form = FeatureOptionForm(request.POST, feature=feature)
    if form.is_valid():
        form.save()
        return _options_response(request, club, source_kind, source, feature)
    return _options_response(
        request,
        club,
        source_kind,
        source,
        feature,
        status=400,
        add_form=form,
        error_messages=_form_errors(form),
    )


@option_admin_required
@require_POST
def option_edit(request, club, source_kind, source_pk, pk, opt_pk):
    source = _source(club, source_kind, source_pk)
    feature = _feature(club, source, pk)
    option = _option(feature, opt_pk)
    form = FeatureOptionForm(request.POST, instance=option, feature=feature)
    if is_hint_action(request.POST):
        form = form.with_hint_action(request.POST)
        if is_htmx(request):
            return _options_response(
                request, club, source_kind, source, feature, bound_option_form=form
            )
        page_form = FeatureForm(club=club, source=source, instance=feature)
        ctx = _edit_ctx(club, source_kind, source, feature, page_form, bound_option_form=form)
        return render(request, "character_options/feature_form.html", ctx)
    if form.is_valid():
        form.save()
        return _options_response(request, club, source_kind, source, feature)
    extra = {
        "bound_option_form": form,
        "row_errors": {option.pk: _form_errors(form)},
        "error_messages": _form_errors(form),
    }
    if is_htmx(request):
        return _options_response(request, club, source_kind, source, feature, status=400, **extra)
    # Render the page instead of a redirect, so the posted rows and their errors stay.
    page_form = FeatureForm(club=club, source=source, instance=feature)
    ctx = _edit_ctx(club, source_kind, source, feature, page_form, **extra)
    return render(request, "character_options/feature_form.html", ctx)


def _set_option_active(request, club, source_kind, source_pk, pk, opt_pk, active):
    source = _source(club, source_kind, source_pk)
    feature = _feature(club, source, pk)
    option = _option(feature, opt_pk)
    option.is_active = active
    option.save(update_fields=["is_active"])
    return _options_response(request, club, source_kind, source, feature)


@option_admin_required
@require_POST
def option_archive(request, club, source_kind, source_pk, pk, opt_pk):
    return _set_option_active(request, club, source_kind, source_pk, pk, opt_pk, False)


@option_admin_required
@require_POST
def option_restore(request, club, source_kind, source_pk, pk, opt_pk):
    return _set_option_active(request, club, source_kind, source_pk, pk, opt_pk, True)


@option_admin_required
@require_POST
def option_delete(request, club, source_kind, source_pk, pk, opt_pk):
    source = _source(club, source_kind, source_pk)
    feature = _feature(club, source, pk)
    option = _option(feature, opt_pk)
    blocker = content_delete_blocker(option)
    if not blocker:
        try:
            option.delete()
        except ProtectedError:
            blocker = "Used by recorded picks. Archive it instead."
    if blocker:
        return _options_response(
            request,
            club,
            source_kind,
            source,
            feature,
            status=400,
            row_errors={option.pk: [blocker]},
            error_messages=[blocker],
        )
    return _options_response(request, club, source_kind, source, feature)
