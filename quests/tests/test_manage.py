from datetime import timedelta

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse
from django.utils import timezone

from items.models import Item
from quests.models import Quest, QuestCompletion, QuestRequirement, QuestReward

HX = {"HTTP_HX_REQUEST": "true"}

TODAY = timezone.localdate


def _post(reqs=(), rews=(), **fields):
    """reqs: (item_id, qty). rews: dict of rew-row fields (item, quantity, pp, gp, sp, cp)."""
    data = {"name": "Test quest", "description": "d", **fields}
    data = {k: ("" if v is None else v) for k, v in data.items()}
    data.update({"req-TOTAL_FORMS": len(reqs), "req-INITIAL_FORMS": 0})
    data.update({"rew-TOTAL_FORMS": len(rews), "rew-INITIAL_FORMS": 0})
    for i, (item, qty) in enumerate(reqs):
        data[f"req-{i}-item"] = item.pk if item else ""
        data[f"req-{i}-quantity"] = qty
    for i, row in enumerate(rews):
        item = row.get("item")
        data[f"rew-{i}-item"] = item.pk if item else ""
        data[f"rew-{i}-quantity"] = row.get("quantity", 0)
        for suffix in ("pp", "gp", "sp", "cp"):
            data[f"rew-{i}-coins_{suffix}"] = row.get(suffix, "")
    return data


def _url(name, club, *args):
    return reverse(f"quests:{name}", args=[club.slug, *args])


def _create(client, club, **kw):
    return client.post(_url("create", club), _post(**kw))


def _all_errors(resp):
    ctx = resp.context
    if not ctx:
        return None
    return ctx["form"].errors, ctx["reqs"].errors, ctx["rews"].errors, ctx["reqs"].non_form_errors()


@pytest.mark.story("Q1")
def test_create_with_mixed_rewards(club_admin_client, club, item, reward_item):
    other = Item.objects.create(club=club, name="Pelt", value_cp=10)
    resp = _create(
        club_admin_client,
        club,
        reqs=[(item, 2), (other, 1)],
        rews=[
            {"item": reward_item, "quantity": 1},
            {"pp": 1, "gp": 2, "sp": 3, "cp": 4},
            {"item": other, "quantity": 2, "gp": 1},
        ],
    )
    assert resp.status_code == 302, _all_errors(resp)
    q = Quest.objects.get(name="Test quest")
    assert q.club == club
    assert q.requirements.count() == 2
    rewards = list(q.rewards.order_by("pk"))
    assert (rewards[0].item, rewards[0].quantity, rewards[0].coins) == (reward_item, 1, 0)
    assert (rewards[1].item, rewards[1].quantity, rewards[1].coins) == (None, 0, 1234)
    assert (rewards[2].item, rewards[2].quantity, rewards[2].coins) == (other, 2, 100)


@pytest.mark.story("Q1")
@pytest.mark.parametrize("who", ["player", "game_master"])
def test_non_admins_get_403(request, login, club, quest, who):
    client = login(request.getfixturevalue(who))
    assert client.get(_url("manage", club)).status_code == 403
    assert client.get(_url("create", club)).status_code == 403
    assert client.post(_url("create", club), {}).status_code == 403
    assert client.get(_url("edit", club, quest.pk)).status_code == 403
    assert client.post(_url("delete", club, quest.pk)).status_code == 403
    assert Quest.objects.filter(pk=quest.pk).exists()


@pytest.mark.story("Q1")
def test_no_requirement(club_admin_client, club, item):
    resp = _create(club_admin_client, club, rews=[{"cp": 5}])
    assert resp.status_code == 200
    assert "Add at least one requirement: an item and how many." in str(
        resp.context["reqs"].non_form_errors()
    )
    assert "error_summary" in resp.context
    assert not Quest.objects.exists()


@pytest.mark.story("Q1")
def test_no_reward(club_admin_client, club, item):
    resp = _create(club_admin_client, club, reqs=[(item, 1)])
    assert resp.status_code == 200
    assert "Add at least one reward: an item or coins." in str(
        resp.context["rews"].non_form_errors()
    )
    assert "error_summary" in resp.context
    assert not Quest.objects.exists()


@pytest.mark.story("Q1")
def test_requirement_quantity_zero(club_admin_client, club, item):
    resp = _create(club_admin_client, club, reqs=[(item, 0)], rews=[{"cp": 5}])
    assert resp.status_code == 200
    assert not Quest.objects.exists()


@pytest.mark.story("Q1")
def test_duplicate_requirement_items(club_admin_client, club, item):
    resp = _create(club_admin_client, club, reqs=[(item, 1), (item, 2)], rews=[{"cp": 5}])
    assert resp.status_code == 200
    assert "only once" in str(resp.context["reqs"].non_form_errors())


@pytest.mark.story("Q1")
def test_empty_reward_row_rejected(club_admin_client, club, item):
    resp = _create(club_admin_client, club, reqs=[(item, 1)], rews=[{"cp": 5}, {"quantity": 3}])
    assert resp.status_code == 200
    assert "Give this reward an item or coins." in str(resp.context["rews"].forms[1].errors)


@pytest.mark.story("Q1")
def test_reward_item_quantity_zero(club_admin_client, club, item, reward_item):
    resp = _create(
        club_admin_client, club, reqs=[(item, 1)], rews=[{"item": reward_item, "quantity": 0}]
    )
    assert resp.status_code == 200
    assert "Quantity must be 1 or more." in str(resp.context["rews"].forms[0].errors)


@pytest.mark.story("Q1")
def test_untouched_extra_reward_row_is_ignored(club_admin_client, club, item):
    data = _post(reqs=[(item, 1)], rews=[{"cp": 5}, {}])
    resp = club_admin_client.post(_url("create", club), data)
    assert resp.status_code == 302, _all_errors(resp)
    assert Quest.objects.get().rewards.count() == 1


@pytest.mark.story("Q1")
def test_quest_manage_rows_have_labels(club_admin_client, club, quest):
    """Rows show Item and Quantity labels (Coins on rewards), a Remove label
    only on saved rows, the quantity help text, and no inline styles.
    Rows render in formset order: requirement rows first, then reward rows."""
    for url in (_url("create", club), _url("edit", club, quest.pk)):
        for headers in ({}, HX):
            resp = club_admin_client.get(url, **headers)
            assert resp.status_code == 200, resp.content.decode()
            html = resp.content.decode()
            # The quantity help text appears once per section, never inside a row.
            assert html.count("It matters for stacked items.") == 2, (
                f"expected the quantity help text once per section on {url}"
            )
            soup = BeautifulSoup(html, "html.parser")
            rows = soup.select("fieldset.wm-quest-row")
            assert rows, f"no quest rows on {url}"
            saved = 0
            row_idx = 0
            for formset in (resp.context["reqs"], resp.context["rews"]):
                for f in formset.forms:
                    row = rows[row_idx]
                    row_idx += 1
                    assert not row.select_one("[style]"), f"inline style in a row on {url}"
                    assert not row.select_one(".form-text"), (
                        f"help text repeated inside a row on {url}"
                    )
                    labels = {label.get_text(" ", strip=True) for label in row.select("label")}
                    assert "Item" in labels, f"missing Item label on {url}"
                    assert "Quantity" in labels, f"missing Quantity label on {url}"
                    is_reward = bool(row.select_one('[name^="rew-"][name$="-coins_pp"]'))
                    if is_reward:
                        assert "Coins" in labels, f"missing Coins label on {url}"
                    else:
                        assert "Coins" not in labels
                    if f.instance.pk:
                        assert "Remove" in labels, f"missing Remove label on saved row ({url})"
                        saved += 1
                    else:
                        assert "Remove" not in labels, f"spare row shows Remove on {url}"
            assert row_idx == len(rows)


@pytest.mark.story("Q1")
def test_one_spare_row_per_section_outside_details(club_admin_client, club, quest):
    """Only the first spare row of each section shows outside
    <details class="wm-quest-more">; the rest hide in it. The block is closed
    on a valid GET, on the page and in the HTMX modal."""
    for url in (_url("create", club), _url("edit", club, quest.pk)):
        for headers in ({}, HX):
            resp = club_admin_client.get(url, **headers)
            assert resp.status_code == 200, resp.content.decode()
            soup = BeautifulSoup(resp.content.decode(), "html.parser")
            details = soup.select_one("details.wm-quest-more")
            assert details is not None, f"missing details block on {url}"
            assert not details.has_attr("open"), f"details open on a valid GET on {url}"
            spares = [
                row
                for row in soup.select("fieldset.wm-quest-row")
                if "wm-quest-row--spare" in (row.get("class") or [])
            ]
            visible = [
                row for row in spares if row.find_parent("details", class_="wm-quest-more") is None
            ]
            inside = [
                row
                for row in spares
                if row.find_parent("details", class_="wm-quest-more") is not None
            ]
            assert len(visible) == 2, f"expected one visible spare row per section on {url}"
            assert len(inside) == 4, f"expected four spare rows in details on {url}"
            for row in visible:
                labels = {label.get_text(" ", strip=True) for label in row.select("label")}
                assert "Remove" not in labels, f"spare row shows Remove on {url}"


@pytest.mark.story("Q1")
def test_value_text_not_in_footer(club_admin_client, club, quest):
    """The "Value: ..." text sits under the item picker, away from the
    Remove checkbox in the row footer. Page and HTMX modal."""
    for url in (_url("edit", club, quest.pk),):
        for headers in ({}, HX):
            resp = club_admin_client.get(url, **headers)
            assert resp.status_code == 200, resp.content.decode()
            html = resp.content.decode()
            assert "Value:" in html, f"no value text on {url}"
            soup = BeautifulSoup(html, "html.parser")
            for footer in soup.select(".wm-quest-row-footer"):
                assert "Value:" not in footer.get_text(" ", strip=True), (
                    f"value text inside the footer on {url}"
                )


@pytest.mark.story("Q1")
def test_details_open_when_spare_row_has_errors(club_admin_client, club, item):
    """A spare row inside <details> that fails validation opens the block, so
    the GM sees the error. Page and HTMX modal."""
    # rews[1] has a quantity but no item and no coins -> row error; form index
    # 1 is the second reward form, i.e. inside <details>.
    data = _post(reqs=[(item, 1)], rews=[{"cp": 5}, {"quantity": 3}])
    for url in (_url("create", club),):
        for headers in ({}, HX):
            resp = club_admin_client.post(url, data, **headers)
            assert resp.status_code == 200, resp.content.decode()
            soup = BeautifulSoup(resp.content.decode(), "html.parser")
            details = soup.select_one("details.wm-quest-more")
            assert details is not None, f"missing details block on {url}"
            assert details.has_attr("open"), f"details did not open on {url}"


@pytest.mark.story("Q1")
def test_delete_without_completions(club_admin_client, club, quest):
    resp = club_admin_client.post(_url("delete", club, quest.pk))
    assert resp.status_code == 302
    assert not Quest.objects.filter(pk=quest.pk).exists()


@pytest.mark.story("Q1")
def test_delete_with_completions_refused(club_admin_client, club, quest, character):
    QuestCompletion.objects.create(quest=quest, character=character, date=TODAY())
    resp = club_admin_client.post(_url("delete", club, quest.pk), follow=True)
    assert Quest.objects.filter(pk=quest.pk).exists()
    assert "has completions" in resp.content.decode()


@pytest.mark.story("Q1")
def test_retired_item_not_offered_and_rejected(club_admin_client, club, item):
    retired = Item.objects.create(club=club, name="Old", value_cp=1, retired=True)
    resp = club_admin_client.get(_url("create", club))
    choices = [c[0].value for c in resp.context["reqs"].forms[0].fields["item"].choices if c[0]]
    assert item.pk in choices and retired.pk not in choices
    resp = _create(club_admin_client, club, reqs=[(retired, 1)], rews=[{"cp": 5}])
    assert resp.status_code == 200
    assert not Quest.objects.exists()


@pytest.mark.story("Q1")
def test_existing_retired_item_kept_on_edit(club_admin_client, club, quest, item):
    item.retired = True
    item.save()
    req = quest.requirements.get()
    rews = list(quest.rewards.order_by("pk"))
    data = {
        "name": "Renamed",
        "description": "",
        "req-TOTAL_FORMS": 1,
        "req-INITIAL_FORMS": 1,
        "req-0-id": req.pk,
        "req-0-quest": quest.pk,
        "req-0-item": item.pk,
        "req-0-quantity": 3,
        "rew-TOTAL_FORMS": len(rews),
        "rew-INITIAL_FORMS": len(rews),
    }
    for i, r in enumerate(rews):
        data[f"rew-{i}-id"] = r.pk
        data[f"rew-{i}-quest"] = quest.pk
        data[f"rew-{i}-item"] = r.item_id or ""
        data[f"rew-{i}-quantity"] = r.quantity
        data[f"rew-{i}-coins_pp"] = "1" if r.coins else ""
    resp = club_admin_client.post(_url("edit", club, quest.pk), data)
    assert resp.status_code == 302, resp.context["reqs"].errors if resp.context else ""
    assert QuestRequirement.objects.get(pk=req.pk).quantity == 3
    quest.refresh_from_db()
    assert quest.name == "Renamed"
    assert QuestReward.objects.filter(quest=quest, coins=1000).exists()


@pytest.mark.story("Q2")
def test_future_quest_listed_upcoming(club_admin_client, club, item):
    start = TODAY() + timedelta(days=5)
    resp = _create(
        club_admin_client,
        club,
        reqs=[(item, 1)],
        rews=[{"cp": 5}],
        start_date=start.isoformat(),
    )
    assert resp.status_code == 302
    html = club_admin_client.get(_url("manage", club)).content.decode()
    assert '<span class="wm-badge wm-badge--info">Upcoming</span>' in html


@pytest.mark.story("Q2")
def test_start_after_end_rejected(club_admin_client, club, item):
    resp = _create(
        club_admin_client,
        club,
        reqs=[(item, 1)],
        rews=[{"cp": 5}],
        start_date="2026-06-10",
        end_date="2026-06-01",
    )
    assert resp.status_code == 200
    assert "end_date" in resp.context["form"].errors
    assert not Quest.objects.exists()


@pytest.mark.story("Q2")
def test_list_labels(club_admin_client, club, quest, upcoming_quest, ended_quest):
    resp = club_admin_client.get(_url("manage", club))
    status = {r["quest"].name: r["status"] for r in resp.context["rows"]}
    assert status == {
        "Pelts for the Tanner": "live",
        "Upcoming quest": "upcoming",
        "Ended quest": "ended",
    }


@pytest.mark.story("Q3")
def test_limits_save_and_show(club_admin_client, club, item):
    resp = _create(
        club_admin_client,
        club,
        reqs=[(item, 1)],
        rews=[{"cp": 5}],
        max_completions=5,
        max_per_character=2,
    )
    assert resp.status_code == 302
    q = Quest.objects.get()
    assert (q.max_completions, q.max_per_character) == (5, 2)
    html = club_admin_client.get(_url("edit", club, q.pk)).content.decode()
    assert 'value="5"' in html and 'value="2"' in html


@pytest.mark.story("Q3")
def test_empty_limits_mean_no_limit(club_admin_client, club, item):
    _create(club_admin_client, club, reqs=[(item, 1)], rews=[{"cp": 5}])
    q = Quest.objects.get()
    assert q.max_completions is None and q.max_per_character is None
    assert "No limit" in club_admin_client.get(_url("manage", club)).content.decode()


@pytest.mark.story("Q3")
@pytest.mark.parametrize("field", ["max_completions", "max_per_character"])
def test_zero_limit_rejected(club_admin_client, club, item, field):
    resp = _create(club_admin_client, club, reqs=[(item, 1)], rews=[{"cp": 5}], **{field: 0})
    assert resp.status_code == 200
    assert field in resp.context["form"].errors
    assert not Quest.objects.exists()


@pytest.mark.story("Q3")
def test_full_status(club_admin_client, club, limited_quest, character):
    QuestCompletion.objects.create(quest=limited_quest, character=character, date=TODAY())
    resp = club_admin_client.get(_url("manage", club))
    row = resp.context["rows"][0]
    assert row["status"] == "full" and row["count"] == 1


@pytest.mark.story("Q4")
def test_list_only_own_club(club_admin_client, club, quest, other_club_quest):
    resp = club_admin_client.get(_url("manage", club))
    names = [r["quest"].name for r in resp.context["rows"]]
    assert names == [quest.name]


@pytest.mark.story("Q4")
def test_other_club_quest_404(club_admin_client, club, other_club_quest):
    assert club_admin_client.get(_url("edit", club, other_club_quest.pk)).status_code == 404
    assert club_admin_client.post(_url("delete", club, other_club_quest.pk)).status_code == 404
    assert Quest.objects.filter(pk=other_club_quest.pk).exists()


@pytest.mark.story("Q4")
def test_other_club_items_not_offered_or_accepted(club_admin_client, club, item, other_club_quest):
    foreign = other_club_quest.requirements.get().item
    resp = club_admin_client.get(_url("create", club))
    for formset in (resp.context["reqs"], resp.context["rews"]):
        choices = [c[0].value for c in formset.forms[0].fields["item"].choices if c[0]]
        assert foreign.pk not in choices
    resp = _create(club_admin_client, club, reqs=[(foreign, 1)], rews=[{"cp": 5}])
    assert resp.status_code == 200
    resp = _create(
        club_admin_client, club, reqs=[(item, 1)], rews=[{"item": foreign, "quantity": 1}]
    )
    assert resp.status_code == 200
    assert not Quest.objects.filter(name="Test quest").exists()


@pytest.mark.story("Q1")
def test_error_summary_on_page(club_admin_client, club, item):
    """Failed Save on full page includes error_summary in context."""
    resp = _create(club_admin_client, club, reqs=[(item, 1)])
    assert resp.status_code == 200
    assert "error_summary" in resp.context
    summary = resp.context["error_summary"]
    assert len(summary) >= 1
    assert any("reward" in msg.lower() for msg, _ in summary)


@pytest.mark.story("Q1")
def test_error_summary_on_htmx(club_admin_client, club, item):
    """Failed Save via HTMX (modal) includes error_summary in context."""
    resp = club_admin_client.post(
        _url("create", club),
        _post(reqs=[(item, 1)]),
        HTTP_HX_Request="true",
    )
    assert resp.status_code == 200
    assert "error_summary" in resp.context
    summary = resp.context["error_summary"]
    assert len(summary) >= 1
    assert any("reward" in msg.lower() for msg, _ in summary)


@pytest.mark.story("Q1")
def test_summary_link_and_field_error_class(club_admin_client, club, item):
    """Field error has summary link and wm-field-error class on the field."""
    resp = _create(
        club_admin_client,
        club,
        reqs=[(item, 1)],
        rews=[{"cp": 5}],
        max_completions=0,
    )
    assert resp.status_code == 200
    html = resp.content.decode()
    # Summary link points to the field
    assert 'href="#id_max_completions"' in html
    # Field has error styling
    assert "wm-field-error" in html


@pytest.mark.story("Q1")
def test_requirement_row_error_shows_on_page(club_admin_client, club, item):
    """Requirement row quantity error shows on full page response."""
    resp = _create(club_admin_client, club, reqs=[(item, 0)], rews=[{"cp": 5}])
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "Ensure this value is greater than or equal to 1." in html
    assert "wm-field-error" in html


@pytest.mark.story("Q1")
def test_reward_row_error_shows_once_in_modal(club_admin_client, club, item):
    """Reward row non-field error shows once per row in modal (HTMX) response
    (not duplicated by {{ f }} as before). Appears in row and in summary."""
    resp = club_admin_client.post(
        _url("create", club),
        _post(reqs=[(item, 1)], rews=[{"quantity": 3}]),
        HTTP_HX_Request="true",
    )
    assert resp.status_code == 200
    html = resp.content.decode()
    count = html.count("Give this reward an item or coins.")
    assert count == 2, f"Expected 2 occurrences (summary + row), found {count}"


@pytest.mark.story("Q1")
def test_summary_absent_on_valid_get(club_admin_client, club, item):
    """Valid GET shows no error_summary."""
    resp = club_admin_client.get(_url("create", club))
    assert resp.status_code == 200
    assert "error_summary" in resp.context
    assert resp.context["error_summary"] == []


@pytest.mark.story("Q1")
def test_summary_links_point_to_existing_elements_page(club_admin_client, club, item):
    """Every summary link href points to an element in the page HTML."""
    resp = _create(
        club_admin_client,
        club,
        reqs=[(item, 0)],
        rews=[{"item": item, "quantity": 0}],
        max_completions=0,
    )
    assert resp.status_code == 200
    html = resp.content.decode()
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    for link in soup.select("[data-error-summary] a"):
        anchor = link.get("href", "").lstrip("#")
        assert soup.find(id=anchor), f"Summary link #{anchor} not found in page HTML"


@pytest.mark.story("Q1")
def test_summary_links_point_to_existing_elements_modal(club_admin_client, club, item):
    """Every summary link href points to an element in the modal (HTMX) HTML."""
    resp = club_admin_client.post(
        _url("create", club),
        _post(
            reqs=[(item, 0)],
            rews=[{"item": item, "quantity": 0}],
            max_completions=0,
        ),
        HTTP_HX_Request="true",
    )
    assert resp.status_code == 200
    html = resp.content.decode()
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    for link in soup.select("[data-error-summary] a"):
        anchor = link.get("href", "").lstrip("#")
        assert soup.find(id=anchor), f"Summary link #{anchor} not found in modal HTML"


@pytest.mark.story("U2432")
def test_edit_page_saves_with_rendered_form_fields(club_admin_client, club, item, reward_item):
    """Post back exactly what the edit page renders: saved rows keep their ids."""
    quest = Quest.objects.create(club=club, name="Round trip", description="old")
    req = QuestRequirement.objects.create(quest=quest, item=item, quantity=2)
    rew = QuestReward.objects.create(quest=quest, item=reward_item, quantity=1, coins=5)
    url = _url("edit", club, quest.pk)
    html = club_admin_client.get(url).content.decode()
    soup = BeautifulSoup(html, "html.parser")
    assert soup.select_one('input[name="req-0-id"]')["value"] == str(req.pk)
    assert soup.select_one('input[name="rew-0-id"]')["value"] == str(rew.pk)
    data = {}
    for el in soup.select("form input, form textarea, form select"):
        name = el.get("name")
        if not name or el.get("type") in ("submit", "button"):
            continue
        if el.get("type") == "checkbox":
            if el.has_attr("checked"):
                data[name] = el.get("value", "on")
        elif el.name == "textarea":
            data[name] = el.text.strip()
        elif el.name == "select":
            opt = el.select_one("option[selected]")
            data[name] = opt["value"] if opt else ""
        else:
            data[name] = el.get("value", "")
    data["description"] = "new"
    resp = club_admin_client.post(url, data)
    assert resp.status_code == 302, resp.content.decode()
    quest.refresh_from_db()
    assert quest.description == "new"
    assert list(quest.requirements.values_list("pk", "quantity")) == [(req.pk, 2)]
    assert list(quest.rewards.values_list("pk", "coins")) == [(rew.pk, 5)]
