import pytest
from django.contrib.messages import get_messages
from django.template import Context, Template
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from character_build import choices
from character_build.build import load_build
from character_build.models import CharacterChoice
from character_options.effects import normalize
from character_options.models import CharacterClass, OptionFeature
from player_characters import setup
from player_characters.models import ABILITIES, PERSONALITY_FIELDS
from spells.tests.factories import caster, wizard_class
from starting_equipment.models import (
    MagicEntitlement,
    StartingEquipmentClassEntry,
    StartingEquipmentTemplate,
)


@pytest.fixture
def in_setup(character):
    character.setup_open = True
    character.save(update_fields=["setup_open"])
    return character


def _fill_scores(character):
    for field, _, _ in ABILITIES:
        setattr(character, field, 10)
    character.save(update_fields=[field for field, _, _ in ABILITIES])


def _fill_origin(character):
    character.char_class = "Fighter"
    character.species = "Human"
    character.background = "Acolyte"
    character.save(update_fields=["char_class", "species", "background"])


def _url(character, key):
    return reverse(f"characters:{key}", args=[character.club.slug, character.pk])


@pytest.mark.story("U802")
@pytest.mark.parametrize("is_caster", [False, True])
@pytest.mark.parametrize("level", [1, 3])
@pytest.mark.parametrize("has_template", [False, True])
def test_registry_applicability(club, in_setup, is_caster, level, has_template):
    cls = (
        wizard_class(club)
        if is_caster
        else CharacterClass.objects.create(club=club, name="Fighter", edition="2024", hit_die=10)
    )
    character = caster(club, in_setup.owner, [(cls, level)], setup_open=True)
    if has_template:
        template = StartingEquipmentTemplate.objects.create(club=club, name="Starter kit")
        StartingEquipmentClassEntry.objects.create(template=template, class_option=cls, coins_cp=50)
        MagicEntitlement.objects.create(
            template=template, min_level=3, max_level=3, rarity="common", count=1
        )

    expected = ["name", "origin"]
    if has_template:
        expected += ["gear"]
        if level == 3:
            expected += ["magic"]
    expected += ["abilities"]
    if level == 3:
        expected += ["hit_points"]
    if is_caster:
        expected += ["spells"]
    expected += ["about"]

    rows = {row.key: row for row in setup.steps(character)}
    assert list(rows) == expected
    assert rows["name"].done and not rows["abilities"].done
    if "magic" in rows:
        assert rows["magic"].locked_reason == "Claim your starting gear first."
        assert setup.step_after(character, "gear").key == "abilities"

    before = setup.progress(character)
    _fill_scores(character)
    character.starting_equipment_claimed = True
    character.save(update_fields=["starting_equipment_claimed"])
    rows = {row.key: row for row in setup.steps(character)}
    assert list(rows) == expected
    assert rows["abilities"].done
    if has_template:
        assert rows["gear"].done
    if "magic" in rows:
        assert not rows["magic"].locked and not rows["magic"].done
        character.starting_items_marked_done_at = timezone.now()
        assert {row.key: row for row in setup.steps(character)}["magic"].done
    assert setup.progress(character).total == before.total == len(rows)


@pytest.mark.story("U802")
def test_registry_reuses_supplied_build(in_setup, django_assert_max_num_queries):
    build = load_build(in_setup)
    with django_assert_max_num_queries(3):
        assert setup.progress(in_setup, "abilities", build=build).position == 3


@pytest.mark.story("U803")
def test_redirect_after_save(in_setup, rf):
    request = rf.post("/")
    fallback = "/fallback/"
    assert setup.next_step(in_setup).key == "origin"
    assert setup.step_after(in_setup, "unknown").key == "origin"
    assert setup.redirect_after_save(request, in_setup, "origin", fallback).url == fallback

    _fill_origin(in_setup)
    assert (
        setup.redirect_after_save(request, in_setup, "origin", fallback).url
        == setup.next_step(in_setup).url
    )
    _fill_scores(in_setup)
    in_setup.description = "From the coast."
    in_setup.save(update_fields=["description"])
    assert setup.next_step(in_setup).key == "about"
    in_setup.height_in = 60
    in_setup.weight_lb = 150
    in_setup.physical_description = "Tall, with a long scar."
    for field in PERSONALITY_FIELDS:
        setattr(in_setup, field, "Stubborn and kind.")
    in_setup.save()
    assert setup.next_step(in_setup) is None
    assert setup.redirect_after_save(request, in_setup, "abilities", fallback).url == setup.hub_url(
        in_setup
    )
    in_setup.setup_open = False
    assert setup.redirect_after_save(request, in_setup, "abilities", fallback).url == fallback


@pytest.mark.story("U802")
def test_hub_and_router(login, player, game_master, other_player, in_setup):
    hub_url = setup.hub_url(in_setup)
    router_url = _url(in_setup, "setup_next")
    player_client = login(player)
    response = player_client.get(hub_url)
    assert response.status_code == 200
    html = response.content.decode()
    assert html.count("<h1>") == 1
    assert "<h1>Set up Aria</h1>" in html
    assert "Back to sheet" in html
    assert 'aria-current="step"' in html
    assert "Done" in html and "To do" in html and "Optional" in html
    assert 'value="ready"' not in html
    assert 'value="stop"' in html
    assert player_client.get(router_url).url == _url(in_setup, "edit") + "#form-details"
    assert login(game_master).get(hub_url).status_code == 200

    other_client = login(other_player)
    assert other_client.get(hub_url).status_code == 403
    assert other_client.get(router_url).status_code == 403
    assert other_client.post(_url(in_setup, "setup_finish"), {"action": "stop"}).status_code == 403

    in_setup.setup_open = False
    in_setup.save(update_fields=["setup_open"])
    assert player_client.get(hub_url).url == setup.sheet_url(in_setup)
    assert player_client.get(router_url).url == setup.sheet_url(in_setup)


@pytest.mark.story("U803")
def test_finish_requires_the_required_steps_but_not_about(login, player, in_setup):
    url = _url(in_setup, "setup_finish")
    client = login(player)
    assert client.get(url).status_code == 405
    assert client.post(url, {"action": "invalid"}).status_code == 400
    blocked = client.post(url, {"action": "ready"})
    assert blocked.url == setup.hub_url(in_setup)
    assert "Finish Class and origin before" in str(next(iter(get_messages(blocked.wsgi_request))))
    in_setup.refresh_from_db()
    assert in_setup.setup_open

    _fill_origin(in_setup)
    _fill_scores(in_setup)
    assert b'value="ready"' in client.get(setup.hub_url(in_setup)).content
    finished = client.post(url, {"action": "ready"})
    assert finished.url == setup.sheet_url(in_setup)
    assert "Aria is ready to play. Open steps stay on your dashboard." in [
        str(message) for message in get_messages(finished.wsgi_request)
    ]
    in_setup.refresh_from_db()
    assert not in_setup.setup_open
    assert in_setup.description == ""


@pytest.mark.story("U803")
def test_stop_keeps_unfinished_steps(login, player, in_setup):
    client = login(player)
    response = client.post(_url(in_setup, "setup_finish"), {"action": "stop"})
    assert response.url == setup.sheet_url(in_setup)
    assert "Open to-dos stay on your list" in str(next(iter(get_messages(response.wsgi_request))))
    in_setup.refresh_from_db()
    assert not in_setup.setup_open
    assert setup.progress(in_setup).left > 0


def _render_tag(tag, request, character):
    return (
        Template("{% load setup_tags %}" + tag)
        .render(Context({"request": request, "character": character}))
        .strip()
    )


@pytest.mark.story("U802")
def test_progress_tag(rf, player, other_player, in_setup):
    request = rf.get("/")
    request.user = player
    tag = '{% setup_progress character "abilities" %}'
    html = _render_tag(tag, request, in_setup)
    assert "Step 3 of 4: Ability scores" in html
    assert 'aria-label="Setup progress"' in html
    assert '<progress max="4" value="3"' in html
    assert setup.hub_url(in_setup) in html
    assert _render_tag('{% setup_progress character "unknown" %}', request, in_setup) == ""

    request.user = other_player
    assert _render_tag(tag, request, in_setup) == ""
    request.user = player
    in_setup.setup_open = False
    assert _render_tag(tag, request, in_setup) == ""
    before_creation = _render_tag('{% setup_progress character "origin" %}', request, None)
    assert "Step 2: Class and origin" in before_creation
    assert "More steps follow, based on your class." in before_creation
    assert "<progress" not in before_creation


@pytest.mark.story("U803")
def test_actions_tag(rf, player, other_player, in_setup):
    request = rf.get("/")
    request.user = player
    tag = '{% setup_actions character "abilities" "Save scores" "/custom-cancel/" %}'
    html = _render_tag(tag, request, in_setup)
    assert "Save and continue" in html and "Skip for now" in html and "Finish later" in html
    assert setup.step_after(in_setup, "abilities").url in html
    assert setup.sheet_url(in_setup) in html

    request.user = other_player
    html = _render_tag(tag, request, in_setup)
    assert "Save scores" in html and 'href="/custom-cancel/"' in html
    assert "Finish later" not in html
    request.user = player
    in_setup.setup_open = False
    html = _render_tag('{% setup_actions character "abilities" "Save scores" %}', request, in_setup)
    assert "Save scores" in html and "Cancel" in html and setup.sheet_url(in_setup) in html
    assert "Skip for now" not in html


@pytest.mark.story("U802")
def test_error_summary_heading():
    context = {"error_summary": [("Give your character a name.", "#name")]}
    assert "Fix 1 problem to save this quest." in render_to_string(
        "components/form_error_summary.html", context
    )
    context["error_summary_heading"] = "Check your character details."
    html = render_to_string("components/form_error_summary.html", context)
    assert "Check your character details." in html
    assert "save this quest" not in html


@pytest.mark.story("U802")
def test_parts_only_step_stays_in_list_after_deferral_and_save(club, in_setup, rf):
    cls = CharacterClass.objects.create(club=club, name="Fighter", edition="2024")
    in_setup.class_option = cls
    in_setup.char_class = cls.name
    in_setup.rules_edition = "2024"
    in_setup.save(update_fields=["class_option", "char_class", "rules_edition"])
    feature = OptionFeature.objects.create(
        club=club,
        character_class=cls,
        name="Skill training",
        effects=normalize(
            [
                {
                    "target": "skill",
                    "key": "choice",
                    "choose": {"count": 1, "from": ["stealth", "arcana"], "same_max": 1},
                    "amount": "proficient",
                }
            ]
        ),
    )

    initial = setup.progress(in_setup, "choices")
    assert initial.step and not initial.step.done
    choices.defer_pick(in_setup, feature, 0, in_setup.owner)
    deferred = setup.progress(in_setup, "choices")
    assert deferred.step and deferred.step.done
    assert deferred.total == initial.total

    choices.restore_pick(in_setup, feature, 0)
    CharacterChoice.objects.create(
        character=in_setup, feature=feature, slot=0, parts={"e1": ["stealth"]}
    )
    complete = setup.progress(in_setup, "choices")
    assert complete.step and complete.step.done
    assert complete.total == initial.total
    assert setup.redirect_after_save(rf.post("/"), in_setup, "choices", "/fallback/").url == (
        setup.step_after(in_setup, "choices").url
    )


@pytest.mark.story("U1464")
def test_hub_offers_ready_while_skipped_steps_are_open(login, player, in_setup):
    _fill_origin(in_setup)
    client = login(player)
    html = client.get(setup.hub_url(in_setup)).content.decode()
    assert 'value="ready"' in html
    assert "Still open" in html
    response = client.post(_url(in_setup, "setup_finish"), {"action": "ready"})
    assert response.url == setup.sheet_url(in_setup)
    in_setup.refresh_from_db()
    assert not in_setup.setup_open


@pytest.mark.story("U1465")
def test_still_open_lists_each_step_with_link_and_cost(login, player, in_setup):
    _fill_origin(in_setup)
    rows = {row.key: row for row in setup.steps(in_setup)}
    html = login(player).get(setup.hub_url(in_setup)).content.decode()
    assert "Still open" in html
    section = html[html.index("Still open") :]
    assert f'href="{rows["abilities"].url}"' in section
    assert rows["abilities"].cost in section
    assert "Optional" in section
    assert "stay on your dashboard" in section


@pytest.mark.story("U1466")
def test_hub_names_the_step_that_blocks(login, player, in_setup):
    client = login(player)
    html = client.get(setup.hub_url(in_setup)).content.decode()
    assert "wm-setup-blocker" in html
    assert 'value="ready"' not in html
    assert "Still open" not in html
    assert [row.key for row in setup.blockers(setup.steps(in_setup))] == ["origin"]
    blocked = client.post(_url(in_setup, "setup_finish"), {"action": "ready"})
    assert "Class and origin" in str(next(iter(get_messages(blocked.wsgi_request))))
    in_setup.refresh_from_db()
    assert in_setup.setup_open


@pytest.mark.story("U1467")
def test_step_list_has_no_ready_row(login, player, in_setup):
    _fill_origin(in_setup)
    _fill_scores(in_setup)
    assert "ready" not in [row.key for row in setup.steps(in_setup)]
    html = login(player).get(setup.hub_url(in_setup)).content.decode()
    steps_list = html[html.index('<ol class="wm-setup-steps">') : html.index("</ol>")]
    assert f'href="{setup.hub_url(in_setup)}"' not in steps_list


@pytest.mark.story("U1468")
def test_finishing_with_open_steps_keeps_them_on_the_dashboard(login, player, in_setup):
    _fill_origin(in_setup)
    response = login(player).post(_url(in_setup, "setup_finish"), {"action": "ready"})
    assert "Open steps stay on your dashboard." in str(
        next(iter(get_messages(response.wsgi_request)))
    )
    in_setup.refresh_from_db()
    assert not in_setup.setup_open
    assert setup.progress(in_setup).left > 0


@pytest.mark.story("U2492")
def test_hub_lists_about_once(login, player, in_setup):
    html = login(player).get(setup.hub_url(in_setup)).content.decode()
    about = reverse("characters:setup_about", args=[in_setup.club.slug, in_setup.pk])
    steps_html = html.split('class="wm-setup-steps"')[1].split("</ol>")[0]
    assert steps_html.count(f'href="{about}') == 1
    about_li = steps_html.split("<li")[-1]
    assert about_li.count("Optional") == 1
    assert "About your character. Still to do" in about_li


@pytest.mark.story("U2492")
def test_about_strip_has_no_gap(login, player, in_setup):
    response = login(player).get(
        reverse("characters:setup_about", args=[in_setup.club.slug, in_setup.pk])
    )
    total = len(setup.steps(in_setup))
    assert f"Step {total} of {total}" in response.content.decode()


@pytest.mark.story("U2492")
def test_dashboard_row_keeps_describe_label(in_setup):
    assert setup.describe_step(in_setup, show_bonus=False).label.startswith(
        "Describe your character"
    )
