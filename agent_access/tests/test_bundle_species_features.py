"""Bundles that create a species or background with its features (A113)."""

import pytest
from django.urls import reverse

from accounts.models import Membership
from agent_access.change_kinds import ChangeInvalid
from agent_access.change_kinds.bundle import flat_to_children, propose_bundle, validate
from agent_access.services.changes import approve, undo
from agent_access.tokens import create_token
from character_options.models import Background, OptionFeature, Species

pytestmark = pytest.mark.django_db
FEATURE_NAMES = {"Trail Sense", "Sure Footing"}


@pytest.fixture
def admin_connection(se_club, django_user_model):
    admin = django_user_model.objects.create_user("feature-admin@example.com")
    Membership.objects.create(user=admin, club=se_club, is_club_admin=True)
    return create_token(admin, se_club, "Admin agent")[0]


def bundle_payload(option_type, name):
    return {
        "character_options": [
            {
                "kind": "character_option_create",
                "option_type": option_type,
                "temp_id": "$x",
                "name": name,
            }
        ],
        "features": [
            {
                "kind": "option_feature_create",
                "temp_id": temp_id,
                "name": feature_name,
                "source_ref": "$x",
                "source_type": option_type,
                "description": "Feature text.",
            }
            for temp_id, feature_name in (("$sense", "Trail Sense"), ("$step", "Sure Footing"))
        ],
    }


@pytest.mark.story("A113")
@pytest.mark.parametrize(
    ("option_type", "model", "name"),
    [("species", Species, "Cliff Elf"), ("backgrounds", Background, "Trail Guide")],
)
def test_one_approval_creates_option_and_features(
    admin_connection, se_club, option_type, model, name
):
    parent, _ = propose_bundle(
        admin_connection, flat_to_children(bundle_payload(option_type, name))
    )
    approve(parent, admin_connection.user)

    option = model.objects.get(club=se_club, name=name)
    assert set(option.features.values_list("name", flat=True)) == FEATURE_NAMES

    undo(parent, admin_connection.user)
    assert not model.objects.filter(pk=option.pk).exists()
    assert not OptionFeature.objects.filter(club=se_club, name__in=FEATURE_NAMES).exists()


@pytest.mark.story("A113")
def test_wrong_feature_source_types_are_reported_together(se_club):
    payload = bundle_payload("species", "Cliff Elf")
    for feature in payload["features"]:
        feature["source_type"] = "backgrounds"

    with pytest.raises(ChangeInvalid, match=r"\$x is a species, not a background\.") as exc:
        validate(se_club, payload)

    assert exc.value.errors == {
        "$sense": "$sense: $x is a species, not a background.",
        "$step": "$step: $x is a species, not a background.",
    }


@pytest.mark.story("A113")
def test_pending_bundle_page_shows_species_and_features(client, admin_connection, se_club):
    parent, _ = propose_bundle(
        admin_connection, flat_to_children(bundle_payload("species", "Cliff Elf"))
    )
    client.force_login(admin_connection.user)
    page = client.get(reverse("agent_access:bundle_detail", args=[se_club.slug, parent.pk]))
    assert page.status_code == 200
    for name in FEATURE_NAMES | {"Cliff Elf"}:
        assert name in page.content.decode()
