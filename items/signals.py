"""Signal receivers that keep generated items in step with their parts.

Every save path that can change a base item or an enchantment funnels into
:func:`items.enchanting.sync_generated_items`:

* ``Item`` post_save (a base item was edited) and ``Enchantment`` post_save
* ``Item.tags`` m2m_changed (tags on a base item)
* The five ``Enchantment`` tag-set m2m_changed tables

Receivers skip generated instances so sync's own ``tags.set`` cannot recurse,
and skip items with no generated rows so a plain save costs at most one extra
query. Retire is a transition: the previous ``retired`` value is stashed in
``pre_save`` and compared in ``post_save``.
"""

from django.db.models.signals import m2m_changed, post_save, pre_save
from django.dispatch import receiver

from .enchanting import sync_generated_items
from .models import Enchantment, Item, ItemTag

_previous_retired = {}  # pk -> retired value stashed in pre_save
_pre_clear_cache = {}  # (sender, pk) -> related pks captured at pre_clear


# ---------------------------------------------------------------------------
# pre_save: stash the previous retired value for items with generated rows
# ---------------------------------------------------------------------------

@receiver(pre_save, sender=Item)
def _stash_item_retired(sender, instance, raw, **kwargs):
    if raw or instance.pk is None or instance.base_item_id is not None:
        return
    has_generated = instance.generated_items.exists()
    instance._sync_has_generated = has_generated
    if not has_generated:
        return
    previous = Item.objects.filter(pk=instance.pk).only("retired").first()
    _previous_retired[instance.pk] = previous.retired if previous is not None else False


@receiver(pre_save, sender=Enchantment)
def _stash_enchantment_retired(sender, instance, raw, **kwargs):
    if raw or instance.pk is None:
        return
    has_generated = instance.generated_items.exists()
    instance._sync_has_generated = has_generated
    if not has_generated:
        return
    previous = Enchantment.objects.filter(pk=instance.pk).only("retired").first()
    _previous_retired[instance.pk] = previous.retired if previous is not None else False


def _retired_changed(instance):
    """True if the instance's retired field flipped since pre_save stashed it."""

    previous = _previous_retired.pop(instance.pk, None)
    return previous is not None and previous != instance.retired


# ---------------------------------------------------------------------------
# post_save: sync after a base item or an enchantment is saved
# ---------------------------------------------------------------------------

@receiver(post_save, sender=Item)
def _sync_item_save(sender, instance, created, raw, **kwargs):
    if raw or created or instance.base_item_id is not None:
        return
    if not getattr(instance, "_sync_has_generated", False):
        return
    if not instance.generated_items.exists():
        return
    sync_generated_items(base=instance, retire_changed=_retired_changed(instance))


@receiver(post_save, sender=Enchantment)
def _sync_enchantment_save(sender, instance, created, raw, **kwargs):
    if raw or created:
        return
    if not getattr(instance, "_sync_has_generated", False):
        return
    if not instance.generated_items.exists():
        return
    sync_generated_items(enchantment=instance, retire_changed=_retired_changed(instance))


# ---------------------------------------------------------------------------
# m2m_changed: tags on a base item, and tag sets on an enchantment
# ---------------------------------------------------------------------------

@receiver(m2m_changed, sender=Item.tags.through)
def _sync_item_tags(sender, instance, action, pk_set, **kwargs):
    """Tags on a base item changed: regenerate its generated items.

    ``instance`` is the Item (forward) or an ItemTag (reverse). Generated items
    are skipped so sync's own ``tags.set`` cannot recurse.
    """

    if isinstance(instance, Item):
        # Forward: tags on an item changed.
        if instance.base_item_id is not None:
            return
        if action == "pre_clear":
            sync_generated_items(base=instance)
            return
        if action in ("post_add", "post_remove", "post_clear"):
            sync_generated_items(base=instance)
        return

    # Reverse: instance is an ItemTag; pk_set holds item pks (empty on clear).
    if action == "pre_clear":
        _pre_clear_cache[(sender, instance.pk)] = set(
            instance.items.values_list("pk", flat=True)
        )
        return
    if action not in ("post_add", "post_remove", "post_clear"):
        return
    affected = list(pk_set or ())
    if not affected:
        affected = list(_pre_clear_cache.pop((sender, instance.pk), ()))
    for item_pk in affected:
        item = Item.objects.filter(pk=item_pk).only("pk", "base_item_id").first()
        if item is not None and item.base_item_id is None:
            sync_generated_items(base=item)


_ENCHANTMENT_TAG_SENDERS = [
    Enchantment.tags_added.through,
    Enchantment.tags_removed.through,
    Enchantment.require_all.through,
    Enchantment.require_any.through,
    Enchantment.require_none.through,
]


def _sync_enchantment_tags(sender, instance, action, pk_set, **kwargs):
    """An enchantment's tag set changed: regenerate its generated items."""

    if isinstance(instance, Enchantment):
        # Forward: an enchantment's tag set changed.
        if action == "pre_clear":
            sync_generated_items(enchantment=instance)
            return
        if action in ("post_add", "post_remove", "post_clear"):
            sync_generated_items(enchantment=instance)
        return

    # Reverse: instance is an ItemTag; pk_set holds enchantment pks (empty on clear).
    if action == "pre_clear":
        _pre_clear_cache[(sender, instance.pk)] = set(
            sender.objects.filter(itemtag=instance).values_list("enchantment", flat=True)
        )
        return
    if action not in ("post_add", "post_remove", "post_clear"):
        return
    affected = list(pk_set or ())
    if not affected:
        affected = list(_pre_clear_cache.pop((sender, instance.pk), ()))
    for enchantment_pk in affected:
        enchantment = Enchantment.objects.filter(pk=enchantment_pk).first()
        if enchantment is not None:
            sync_generated_items(enchantment=enchantment)


for _sender in _ENCHANTMENT_TAG_SENDERS:
    m2m_changed.connect(
        _sync_enchantment_tags,
        sender=_sender,
        dispatch_uid=f"items.signals._sync_enchantment_tags.{_sender._meta.label_lower}",
    )
