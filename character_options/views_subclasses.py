"""Admin views for a class's subclasses."""

from django.db.models import Count
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from character_options import views_content as content
from character_options.forms_content import SubclassForm
from character_options.models import CharacterClass, Subclass
from character_options.views import option_admin_required


def _class_and_urls(club, class_pk):
    cls = get_object_or_404(CharacterClass.objects.for_club(club), pk=class_pk)
    return cls, reverse("character_options:subclass_list", args=[club.slug, cls.pk])


def _subclass(club, cls, pk):
    return get_object_or_404(Subclass.objects.for_club(club), character_class=cls, pk=pk)


def _url(name, club, cls, sub):
    return reverse(f"character_options:subclass_{name}", args=[club.slug, cls.pk, sub.pk])


@option_admin_required
def subclass_list(request, club, class_pk):
    """List a class's subclasses, active and archived."""
    cls, _list_url = _class_and_urls(club, class_pk)
    rows = list(
        Subclass.objects.for_club(club)
        .filter(character_class=cls)
        .select_related("character_class")
        .annotate(feature_count=Count("features", distinct=True))
        .order_by("sort_order", "name")
    )
    ctx = {
        "club": club,
        "character_class": cls,
        "kind_obj": content.SUBCLASS_KIND,
        "rows": rows,
        **content.srd_context(rows),
    }
    return render(request, "character_options/subclass_list.html", ctx)


@option_admin_required
def subclass_create(request, club, class_pk):
    """Add a subclass (modal or page)."""
    cls, list_url = _class_and_urls(club, class_pk)
    return content.form_view(
        request,
        club,
        form_class=SubclassForm,
        form_kwargs={"club": club, "character_class": cls},
        instance=None,
        kind_obj=content.SUBCLASS_KIND,
        list_url=list_url,
    )


@option_admin_required
def subclass_edit(request, club, class_pk, pk):
    """Edit a subclass (modal or page)."""
    cls, list_url = _class_and_urls(club, class_pk)
    return content.form_view(
        request,
        club,
        form_class=SubclassForm,
        form_kwargs={"club": club, "character_class": cls},
        instance=_subclass(club, cls, pk),
        kind_obj=content.SUBCLASS_KIND,
        list_url=list_url,
    )


@option_admin_required
@require_POST
def subclass_archive(request, club, class_pk, pk):
    cls, list_url = _class_and_urls(club, class_pk)
    return content.set_active(
        request, _subclass(club, cls, pk), content.SUBCLASS_KIND, list_url, False
    )


@option_admin_required
@require_POST
def subclass_restore(request, club, class_pk, pk):
    cls, list_url = _class_and_urls(club, class_pk)
    return content.set_active(
        request, _subclass(club, cls, pk), content.SUBCLASS_KIND, list_url, True
    )


@option_admin_required
def subclass_delete(request, club, class_pk, pk):
    """Confirm and delete an unused subclass."""
    cls, list_url = _class_and_urls(club, class_pk)
    sub = _subclass(club, cls, pk)
    return content.delete_view(
        request,
        club,
        sub,
        kind_obj=content.SUBCLASS_KIND,
        list_url=list_url,
        confirm_url=_url("delete", club, cls, sub),
    )


@option_admin_required
@require_POST
def subclass_move(request, club, class_pk, pk):
    """Move a subclass within its class."""
    cls, list_url = _class_and_urls(club, class_pk)
    sub = _subclass(club, cls, pk)
    siblings = Subclass.objects.for_club(club).filter(character_class=cls)
    return content.move_view(request, sub, list_url, queryset=siblings)
