import pytest
from django.urls import reverse

from agent_access.models import ProposedBatch, ProposedLine
from agent_access.services.confirm import ConfirmError, confirm_batch
from items.enchanting import EnchantingError, get_or_create_generated_item
from items.models import Item
from items.tests.factories import make_enchantment, make_item_tag
from ledger.models import LedgerEntry
from ledger.services import item_quantities

pytestmark = [pytest.mark.story("A55"), pytest.mark.django_db]


@pytest.fixture
def sword(club):
    return Item.objects.create(club=club, name="Longsword", value_cp=1500)


@pytest.fixture
def plus_one(club):
    return make_enchantment(club)


def line(character, sword, ench, **kw):
    return {
        "character_id": character.pk,
        "base_item_id": sword.pk,
        "enchantment_id": ench.pk,
        **kw,
    }


def propose(call, secret, lines, key="k1"):
    return call(secret, "propose_awards", idempotency_key=key, lines=lines)


def service_message(base, ench, choice=""):
    with pytest.raises(EnchantingError) as exc:
        get_or_create_generated_item(base, ench, choice)
    return str(exc.value)


def test_propose_valid(call, gm_connection, character, sword, plus_one):
    err, res = propose(call, gm_connection[1], [line(character, sword, plus_one)])
    assert not err
    data = res["structuredContent"]["lines"][0]
    assert data["item_id"] is None and data["base_item_id"] == sword.pk
    assert data["enchantment_id"] == plus_one.pk
    assert data["item_name"] == "Longsword +1 (from Longsword)"
    stored = ProposedLine.objects.get()
    assert stored.item == sword and stored.enchantment == plus_one and stored.quantity == 1
    err, got = call(gm_connection[1], "get_batch", batch_id=stored.batch_id)
    assert got["structuredContent"]["lines"][0] == data


def test_propose_canonical_choice(call, gm_connection, character, sword, club):
    ench = make_enchantment(club, name_pattern="{base} of Warding", choices=["Fire", "Cold"])
    err, _ = propose(
        call, gm_connection[1], [line(character, sword, ench, enchantment_choice="fire")]
    )
    assert not err
    assert ProposedLine.objects.get().enchantment_choice == "Fire"


def test_propose_refusals_match_service(
    call, gm_connection, character, sword, club, other_club, plus_one
):
    secret = gm_connection[1]
    tag = make_item_tag(club, "Blade")
    banned = make_enchantment(club, name_pattern="{base} Bane", require_all=[tag])
    choosy = make_enchantment(club, name_pattern="{base} Ward", choices=["Fire"])
    retired = make_enchantment(club, name_pattern="{base} Old", retired=True)
    cases = [
        (line(character, sword, banned), banned, ""),
        (line(character, sword, choosy), choosy, ""),
        (line(character, sword, choosy, enchantment_choice="Acid"), choosy, "Acid"),
        (line(character, sword, plus_one, enchantment_choice="Odd"), plus_one, "Odd"),
        (line(character, sword, retired), retired, ""),
    ]
    for ln, ench, choice in cases:
        err, res = propose(call, secret, [ln])
        assert err or res.get("isError")
        text = str(res)
        assert service_message(sword, ench, choice) in text.replace("\\'", "'")
    assert not ProposedBatch.objects.exists()


def test_propose_shape_refusals(call, gm_connection, character, sword, item, other_club, plus_one):
    secret = gm_connection[1]
    foreign = make_enchantment(other_club)
    bad = [
        line(character, sword, foreign),
        line(character, sword, plus_one, item_id=item.pk),
        {"character_id": character.pk, "enchantment_id": plus_one.pk},
        {"character_id": character.pk, "base_item_id": sword.pk},
    ]
    for ln in bad:
        err, res = propose(call, secret, [ln])
        assert err or res.get("isError")
    assert not ProposedBatch.objects.exists()


@pytest.fixture
def batch(club, game_master, gm_connection, character, sword, plus_one):
    b = ProposedBatch.objects.create(
        club=club,
        connection=gm_connection[0],
        user=game_master,
        date="2026-05-01",
        idempotency_key="k",
    )
    ProposedLine.objects.create(
        batch=b, character=character, item=sword, enchantment=plus_one, quantity=2
    )
    return b


def test_confirm_makes_item(batch, club, game_master, character, sword, plus_one):
    confirm_batch(club=club, batch_id=batch.pk, actor=game_master)
    made = Item.objects.get(base_item=sword, enchantment=plus_one)
    assert item_quantities(character)[made.pk] == 2
    assert LedgerEntry.objects.filter(agent_batch=batch).count() == 1


def test_confirm_reuses_item(batch, club, game_master, character, sword, plus_one):
    existing = get_or_create_generated_item(sword, plus_one)
    confirm_batch(club=club, batch_id=batch.pk, actor=game_master)
    assert Item.objects.filter(enchantment=plus_one).count() == 1
    assert item_quantities(character)[existing.pk] == 2


def test_confirm_reports_problem(batch, club, game_master, sword, plus_one):
    plus_one.retired = True
    plus_one.save()
    with pytest.raises(ConfirmError) as exc:
        confirm_batch(club=club, batch_id=batch.pk, actor=game_master)
    assert exc.value.messages[0].startswith("Line 1: ")
    assert not LedgerEntry.objects.filter(agent_batch=batch).exists()
    assert not Item.objects.filter(enchantment=plus_one).exists()


def test_review_page_and_edit(batch, gm_client, club, item):
    page = gm_client.get(reverse("agent_access:batch_detail", args=[club.slug, batch.pk]))
    assert "Longsword +1 (from Longsword)" in page.content.decode()
    ln = batch.lines.get()
    post = {
        f"line-{ln.pk}-character": ln.character_id,
        f"line-{ln.pk}-item": item.pk,
        f"line-{ln.pk}-quantity": 1,
    }
    for s in ("pp", "gp", "sp", "cp"):
        post[f"line-{ln.pk}-coins_{s}"] = ""
    gm_client.post(reverse("agent_access:batch_line_edit", args=[club.slug, batch.pk, ln.pk]), post)
    ln.refresh_from_db()
    assert ln.item == item and ln.enchantment is None
