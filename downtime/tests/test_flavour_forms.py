import pytest
from django.core.management import call_command
from django.urls import reverse

from downtime.models import DowntimeAction, DowntimeEntry
from downtime.tests.test_d2_views import form_data

pytestmark = [pytest.mark.django_db, pytest.mark.story("U526")]


def url(name, club, *args):
    return reverse(f"downtime:{name}", args=[club.slug, *args])


def test_plain_form_creates_flavour(login, club, club_admin):
    data = form_data(**{"entries-0-flavour": "The line bites."})
    assert login(club_admin).post(url("action_new", club), data).status_code == 302
    assert DowntimeEntry.objects.get(label="Trout").flavour == "The line bites."


def test_plain_form_edits_flavour(login, club, club_admin, action):
    entry = DowntimeEntry.objects.create(action=action, label="Bread", weight=1, order=0)
    data = form_data(
        **{
            "entries-INITIAL_FORMS": "1",
            "entries-0-id": str(entry.pk),
            "entries-0-label": "Bread",
            "entries-0-flavour": "Warm and golden.",
            "entries-0-items-TOTAL_FORMS": "0",
        }
    )
    r = login(club_admin).post(url("action_edit", club, action.pk), data)
    assert r.status_code == 302
    entry.refresh_from_db()
    assert entry.flavour == "Warm and golden."


def test_plain_form_renders_input_and_refuses_long_line(login, club, club_admin, action, entries):
    client = login(club_admin)
    body = client.get(url("action_edit", club, action.pk)).content.decode()
    assert 'maxlength="200"' in body and "The oven sputters out." in body
    data = form_data(
        **{
            "entries-INITIAL_FORMS": "1",
            "entries-0-id": str(entries[0].pk),
            "entries-0-label": "Bread",
            "entries-0-flavour": "x" * 201,
            "entries-0-items-TOTAL_FORMS": "0",
        }
    )
    assert client.post(url("action_edit", club, action.pk), data).status_code == 200
    entries[0].refresh_from_db()
    assert entries[0].flavour == ""


def test_plain_form_is_club_scoped(login, club, club_admin, other_club_action):
    r = login(club_admin).get(url("action_edit", club, other_club_action.pk))
    assert r.status_code == 404


def test_plain_edit_renders_textarea(login, club, club_admin, action):
    body = login(club_admin).get(url("action_edit", club, action.pk)).content.decode()
    assert "<textarea" in body
    assert 'maxlength="200"' in body
    assert "The oven sputters out." in body


def test_plain_edit_joins_newlines(login, club, club_admin, action):
    entry = DowntimeEntry.objects.create(action=action, label="Bread", weight=1, order=0)
    client = login(club_admin)
    data = form_data(
        **{
            "entries-INITIAL_FORMS": "1",
            "entries-0-id": str(entry.pk),
            "entries-0-label": "Bread",
            "entries-0-flavour": "Warm and golden.\nSecond line.",
            "entries-0-items-TOTAL_FORMS": "0",
        }
    )
    assert client.post(url("action_edit", club, action.pk), data).status_code == 302
    entry.refresh_from_db()
    assert entry.flavour == "Warm and golden. Second line."


def _builder_reward(client, base, label, **fields):
    page = client.get(f"{base}&entry=new")
    assert page.status_code == 200
    return client.post(
        f"{base}&entry=new",
        {
            "operation": "reward",
            "revision": page.context["revision"],
            "label": label,
            "weight": 1,
            "position": 1,
            "shown": "on",
            "form-TOTAL_FORMS": 1,
            "form-INITIAL_FORMS": 0,
            **fields,
        },
    )


def _builder_outcome(client, action):
    base = reverse("downtime:adventure_builder", args=[action.club.slug, action.pk])
    page = client.get(base)
    r = client.post(
        base,
        {"operation": "prompt", "revision": page.context["revision"], "text": "Start"},
    )
    assert r.status_code == 302
    page = client.get(f"{base}?choice=new")
    r = client.post(
        f"{base}?choice=new",
        {
            "operation": "choice",
            "revision": page.context["revision"],
            "label": "Go",
            "gate_kind": "none",
            "target": "outcome",
        },
    )
    assert r.status_code == 302
    return base, r.url


def test_builder_saves_and_shows_flavour(login, club_admin, action):
    client = login(club_admin)
    base, outcome = _builder_outcome(client, action)
    r = _builder_reward(client, outcome, "Apple", flavour="Crisp and sweet.")
    assert r.status_code == 302, r.context and r.context.get("problems")
    assert b"Crisp and sweet." in client.get(outcome).content
    form = client.get(f"{outcome}&entry=0").context["reward_form"]
    assert form.initial["flavour"] == "Crisp and sweet."
    page = client.get(base)
    r = client.post(base, {"operation": "save", "revision": page.context["revision"]})
    assert r.status_code == 302
    assert DowntimeEntry.objects.get(label="Apple").flavour == "Crisp and sweet."


def test_builder_refuses_long_flavour(login, club_admin, action):
    client = login(club_admin)
    _, outcome = _builder_outcome(client, action)
    r = _builder_reward(client, outcome, "Apple", flavour="x" * 201)
    assert r.status_code == 200
    assert r.context["reward_form"].errors["flavour"]


def test_builder_renders_textarea(login, club_admin, action):
    client = login(club_admin)
    base, outcome = _builder_outcome(client, action)
    page = client.get(f"{outcome}&entry=new")
    assert page.status_code == 200
    assert b"<textarea" in page.content
    assert b'maxlength="200"' in page.content
    assert b"The oven sputters out." in page.content


def test_builder_joins_newlines(login, club_admin, action):
    client = login(club_admin)
    base, outcome = _builder_outcome(client, action)
    r = _builder_reward(client, outcome, "Apple", flavour="Crisp and sweet.\nSecond line.")
    assert r.status_code == 302, r.context and r.context.get("problems")
    page = client.get(base)
    r = client.post(base, {"operation": "save", "revision": page.context["revision"]})
    assert r.status_code == 302
    assert DowntimeEntry.objects.get(label="Apple").flavour == "Crisp and sweet. Second line."


def test_demo_outcomes_have_flavour():
    call_command("seed_demo", verbosity=0)
    burnt = DowntimeEntry.objects.get(action__name="Work at a bakery", label="Burned loaf, no pay")
    assert burnt.coins == 0 and burnt.flavour
    crossing = DowntimeEntry.objects.get(
        action__name="Explore the old watchtower", label="A safe crossing"
    )
    assert crossing.coins == 0 and crossing.flavour
    assert DowntimeAction.objects.filter(name="Work at a bakery").exists()


def test_flavor_labels_use_american_spelling():
    from downtime.adventure.builder_forms import RewardForm
    from downtime.forms import EntryForm

    assert RewardForm.base_fields["flavour"].label == "Flavor line"
    assert EntryForm.base_fields["flavour"].label == "Flavor line"
    assert DowntimeEntry._meta.get_field("flavour").verbose_name == "flavor"
