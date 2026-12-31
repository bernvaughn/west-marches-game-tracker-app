import datetime
import io
import json
import zipfile

import pytest
from django.apps import apps
from django.core.management import call_command
from django.utils import timezone

from accounts.models import Club, ClubInviteLink, Membership, User, WhitelistEntry
from agent_access.models import AgentConnection
from character_options.models import Background
from core import club_export
from core.club_export import (
    POLICY,
    Export,
    ExportBusy,
    build_export,
    club_models,
    request_export,
    run_pending,
)
from core.club_purge import collect_club_rows
from core.models import ClubExport
from items.models import Item
from mail.jobs import registered_jobs
from play_sessions.models import SessionSettings
from player_characters.models import Character

pytestmark = pytest.mark.django_db

SECRETS = {
    "invite": "INVITETOKEN-abc123",
    "hash": "HASHVALUE-deadbeef",
    "prefix": "PFX-zz9",
    "feed": "FEEDTOKEN-qq77",
    "email": "member-secret@example.com",
    "whitelist": "waiting-secret@example.com",
}


def _fill(club, tag):
    owner = User.objects.create_user(
        f"{tag}-{SECRETS['email']}", password="pw", display_name=f"Name {tag}"
    )
    member = Membership.objects.create(user=owner, club=club)
    Character.objects.create(
        club=club,
        owner=member,
        name=f"Hero {tag}",
        physical_description=f"Cloak {tag}",
        appearance_bonus_given=True,
        height_in=62,
        weight_lb=150,
        personality_traits=f"Brave {tag}",
        ideals=f"Freedom {tag}",
        bonds=f"Sister {tag}",
        flaws=f"Greedy {tag}",
    )
    Item.objects.create(club=club, name=f"Sword {tag}")
    AgentConnection.objects.create(
        user=owner,
        club=club,
        kind="token",
        token_hash=f"{SECRETS['hash']}-{tag}",
        token_prefix=f"{SECRETS['prefix']}-{tag}",
    )
    SessionSettings.objects.create(
        club=club,
        appearance_bonus_points=0,
        personality_bonus_points=5,
        feed_token=f"{SECRETS['feed']}-{tag}",
    )
    ClubInviteLink.objects.create(
        club=club,
        token=f"{SECRETS['invite']}-{tag}",
        expires_at=timezone.now() + datetime.timedelta(days=1),
    )
    WhitelistEntry.objects.create(club=club, email=f"{tag}-{SECRETS['whitelist']}")
    return owner


def _zip(data):
    return zipfile.ZipFile(io.BytesIO(data))


def _resolve(row_obj, path):
    obj = row_obj
    for part in path.split("__"):
        obj = getattr(obj, part)
    return obj


@pytest.mark.story("U595")
def test_every_club_model_has_a_policy_entry():
    labels = {m._meta.label for m in club_models()}
    assert labels == set(POLICY)
    for label, rule in POLICY.items():
        if isinstance(rule, Export):
            model = apps.get_model(label)
            names = {f.name for f in model._meta.get_fields()}
            assert rule.drop <= names, label


@pytest.mark.story("U595")
def test_zip_holds_no_secrets_and_no_other_club(club, other_club):
    owner = _fill(club, "a")
    _fill(other_club, "b")
    owner.set_password("a-real-password")
    owner.save()
    zf = _zip(build_export(club))
    characters = json.loads(zf.read("data/player_characters.character.json"))
    assert [row["fields"]["physical_description"] for row in characters] == ["Cloak a"]
    assert [(r["fields"]["height_in"], r["fields"]["weight_lb"]) for r in characters] == [(62, 150)]
    fields = characters[0]["fields"]
    assert fields["appearance_bonus_given"] is True
    assert fields["personality_bonus_given"] is False
    settings = json.loads(zf.read("data/play_sessions.sessionsettings.json"))
    assert settings[0]["fields"]["appearance_bonus_points"] == 0
    assert settings[0]["fields"]["personality_bonus_points"] == 5
    assert [fields[k] for k in ("personality_traits", "ideals", "bonds", "flaws")] == [
        "Brave a",
        "Freedom a",
        "Sister a",
        "Greedy a",
    ]
    names = zf.namelist()
    assert "manifest.json" in names and "people.json" in names
    text = "".join(zf.read(n).decode() for n in names)
    for value in SECRETS.values():
        assert value not in text
    assert owner.password not in text
    assert "pbkdf2" not in text
    assert "Hero b" not in text and "Sword b" not in text
    assert "Hero a" in text and "Sword a" in text
    manifest = json.loads(zf.read("manifest.json"))
    assert manifest["format"] == 1
    assert manifest["club"]["slug"] == club.slug
    for name in names:
        if not name.startswith("data/"):
            continue
        rows = json.loads(zf.read(name))
        label = rows[0]["model"] if rows else None
        if label is None:
            continue
        model = apps.get_model(label)
        assert manifest["counts"][model._meta.label] == len(rows)
        for row in rows:
            instance = model._base_manager.get(pk=row["pk"])
            assert _resolve(instance, model.club_path).pk == club.pk
    assert "core.ClubExport" in manifest["left_out"]
    assert "accounts.WhitelistEntry" in manifest["left_out"]
    people = json.loads(zf.read("people.json"))
    assert people == {str(owner.pk): "Name a"}


@pytest.mark.story("U2420")
def test_export_includes_background_prompts(club):
    prompts = {
        "personality_traits_prompts": "What habit stayed with you?\nWhy?",
        "ideals_prompts": "What matters most?",
        "bonds_prompts": "Who do you miss?",
        "flaws_prompts": "What tempts you?",
    }
    Background.objects.create(club=club, name="Guard", **prompts)
    with _zip(build_export(club)) as archive:
        rows = json.loads(archive.read("data/character_options.background.json"))
    assert prompts.items() <= rows[0]["fields"].items()


@pytest.mark.story("U596")
def test_one_active_export_per_club(club, other_club):
    first = request_export(club, None)
    with pytest.raises(ExportBusy):
        request_export(club, None)
    request_export(other_club, None)
    run_pending()
    first.refresh_from_db()
    assert first.status == "ready"
    request_export(club, None)


@pytest.mark.story("U596")
def test_run_pending_makes_one_export_per_call(club, other_club):
    a = request_export(club, None)
    b = request_export(other_club, None)
    run_pending()
    a.refresh_from_db()
    b.refresh_from_db()
    assert (a.status, b.status) == ("ready", "pending")
    assert a.size_bytes == len(a.content)
    assert a.expires_at - a.finished_at == datetime.timedelta(days=7)
    run_pending()
    b.refresh_from_db()
    assert b.status == "ready"


@pytest.mark.story("U596")
def test_too_large_export_fails(club, monkeypatch):
    _fill(club, "a")
    monkeypatch.setattr(club_export, "MAX_BYTES", 10)
    export = request_export(club, None)
    run_pending()
    export.refresh_from_db()
    assert export.status == "failed"
    assert "50 MB" in export.error
    assert not export.content


@pytest.mark.story("U596")
def test_unexpected_error_is_plain(club, monkeypatch):
    def boom(club):
        raise RuntimeError("secret internals")

    monkeypatch.setattr(club_export, "build_export", boom)
    export = request_export(club, None)
    run_pending()
    export.refresh_from_db()
    assert export.status == "failed"
    assert "secret internals" not in export.error


@pytest.mark.story("U596")
def test_expiry_clears_content(club, other_club):
    old = ClubExport.objects.create(
        club=club, status="ready", content=b"x", expires_at=timezone.now() - datetime.timedelta(1)
    )
    fresh = ClubExport.objects.create(
        club=other_club,
        status="ready",
        content=b"y",
        expires_at=timezone.now() + datetime.timedelta(1),
    )
    run_pending()
    old.refresh_from_db()
    fresh.refresh_from_db()
    assert old.status == "expired" and old.content is None
    assert fresh.status == "ready" and bytes(fresh.content) == b"y"


@pytest.mark.story("U596")
def test_stale_running_export_fails(club):
    export = ClubExport.objects.create(
        club=club, status="running", started_at=timezone.now() - datetime.timedelta(hours=2)
    )
    run_pending()
    export.refresh_from_db()
    assert export.status == "failed"


@pytest.mark.story("U596")
def test_job_is_registered():
    assert "club_exports" in dict(registered_jobs())


@pytest.mark.story("U596")
def test_purge_sees_export_rows(club):
    export = request_export(club, None)
    delete, _null = collect_club_rows(club)
    assert export.pk in delete[ClubExport]


def test_seeded_demo_club_exports():
    call_command("seed_demo", unusable_passwords=True, no_site_admin=True, stdout=io.StringIO())
    club = Club.objects.order_by("pk").first()
    zf = _zip(build_export(club))
    assert json.loads(zf.read("manifest.json"))["counts"]["items.Item"] > 0
