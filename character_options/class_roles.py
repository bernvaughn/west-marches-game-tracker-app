"""Mark the SRD "Core <Class> Traits" features as first class only."""


def mark_first_class_traits_in(option_feature_model, club=None):
    """Set ``first`` on SRD "Core <Class> Traits" class features whose role is ``any``.

    Works on the real or a historical model, so a migration can call it. Active and
    archived features count.

    Args:
        option_feature_model: The OptionFeature model (real or historical).
        club: Limit to one club when given.

    Returns:
        int: How many features were marked.
    """
    rows = option_feature_model.objects.filter(
        is_srd=True, class_role="any", character_class__isnull=False
    )
    if club is not None:
        rows = rows.filter(club=club)
    ids = [
        row.pk
        for row in rows.select_related("character_class")
        if row.name.strip().lower() == f"core {row.character_class.name.strip()} traits".lower()
    ]
    if not ids:
        return 0
    return option_feature_model.objects.filter(pk__in=ids).update(class_role="first")


def mark_first_class_traits(club=None):
    """Mark SRD Core Traits as first class only. The SRD seeder calls this.

    Returns:
        int: How many features were marked.
    """
    from character_options.models import OptionFeature

    return mark_first_class_traits_in(OptionFeature, club)
