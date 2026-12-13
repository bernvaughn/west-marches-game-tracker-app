from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator


class DowntimeEntry(models.Model):
    club_path = models.CharField(max_length=200, null=True)
    action = models.ForeignKey(
        'DowntimeAction', on_delete=models.CASCADE, related_name='entries'
    )
    label = models.CharField(max_length=200)
    weight = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    coins = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    order = models.PositiveIntegerField(default=0)
    outcome = models.ForeignKey(
        'AdventureOutcome', on_delete=models.SET_NULL, null=True, related_name='entries'
    )
    shown = models.BooleanField(default=True)

    class Meta:
        ordering = ['order', 'id']


class DowntimeEntryItem(models.Model):
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    entry = models.ForeignKey(
        'DowntimeEntry', on_delete=models.CASCADE, related_name='items'
    )
    item = models.ForeignKey(
        'Item', on_delete=models.PROTECT, related_name='+'
    )

    class Meta:
        ordering = ['id']


class DowntimePointEntry(models.Model):
    delta = models.IntegerField()
    note = models.TextField(blank=True)
    date = models.DateField(default=models.DateField().default)
    kind = models.CharField(
        choices=[
            ('award', 'Award'),
            ('remove', 'Remove'),
            ('spend', 'Spend'),
            ('request', 'Request')
        ],
        max_length=10
    )
    source = models.CharField(blank=True, max_length=200)
    created = models.DateTimeField(auto_now_add=True)
    character = models.ForeignKey(
        'PlayerCharacter', on_delete=models.PROTECT, related_name='downtime_point_entries'
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.PROTECT,
        related_name='+'
    )

    class Meta:
        ordering = ['-date', '-id']


class DowntimePointRequest(models.Model):
    points = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    note = models.TextField(blank=True)
    status = models.CharField(
        choices=[
            ('pending', 'Pending'),
            ('approved', 'Approved'),
            ('declined', 'Declined')
        ],
        default='pending',
        max_length=10
    )
    decided_at = models.DateTimeField(blank=True, null=True)
    created = models.DateTimeField(auto_now_add=True)
    characters = models.ManyToManyField(blank=True, to='PlayerCharacter')
    club = models.ForeignKey(
        'Club', on_delete=models.CASCADE, related_name='downtime_point_requests'
    )
    decided_by = models.ForeignKey(
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name='decided_downtime_requests',
        to='accounts.Membership'
    )
    requested_by = models.ForeignKey(
        on_delete=models.CASCADE,
        related_name='downtime_point_requests',
        to='accounts.Membership'
    )

    class Meta:
        ordering = ['-created']


class DowntimeResult(models.Model):
    club_path = models.CharField(max_length=200, null=True)
    character = models.ForeignKey(
        'PlayerCharacter', on_delete=models.PROTECT
    )
    action = models.ForeignKey(
        'DowntimeAction', on_delete=models.PROTECT
    )
    entry = models.ForeignKey(
        'DowntimeEntry', on_delete=models.SET_NULL, null=True
    )
    ledger_entry = models.ForeignKey(
        'LedgerLedgerentry', on_delete=models.SET_NULL, null=True
    )
    path = models.JSONField(default=list)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created']


class AdventurePrompt(models.Model):
    club_path = models.CharField(max_length=200, null=True)
    action = models.ForeignKey(
        'DowntimeAction', on_delete=models.SET_NULL, null=True
    )
    text = models.TextField(null=True)
    order = models.IntegerField()
    is_root = models.BooleanField()

    class Meta:
        ordering = ['order']


class AdventureChoice(models.Model):
    club_path = models.CharField(max_length=200, null=True)
    prompt = models.ForeignKey(
        'AdventurePrompt', on_delete=models.SET_NULL, null=True
    )
    label = models.CharField(max_length=200, null=True)
    hint = models.CharField(max_length=200, null=True)
    order = models.IntegerField()
    gate_kind = models.CharField(max_length=10, null=True)
    gate_item_id = models.IntegerField(null=True)
    gate_tag_id = models.IntegerField(null=True)
    gate_ability = models.CharField(max_length=100, null=True)
    gate_min = models.SmallIntegerField(null=True)
    next_prompt = models.ForeignKey(
        'AdventurePrompt', on_delete=models.SET_NULL, null=True
    )
    outcome = models.ForeignKey(
        'AdventureOutcome', on_delete=models.SET_NULL, null=True
    )

    class Meta:
        ordering = ['order']


class AdventureOutcome(models.Model):
    club_path = models.CharField(max_length=200, null=True)
    action = models.ForeignKey(
        'DowntimeAction', on_delete=models.SET_NULL, null=True
    )
    text = models.TextField()
    weight = models.IntegerField()
    order = models.IntegerField()

    class Meta:
        ordering = ['order']


class AdventureRun(models.Model):
    club_path = models.CharField(max_length=200, null=True)
    character = models.ForeignKey(
        'PlayerCharacter', on_delete=models.PROTECT
    )
    action = models.ForeignKey(
        'DowntimeAction', on_delete=models.PROTECT
    )
    current_prompt = models.ForeignKey(
        'AdventurePrompt', on_delete=models.SET_NULL, null=True
    )
    result = models.ForeignKey(
        'DowntimeResult', on_delete=models.SET_NULL, null=True
    )
    created = models.DateTimeField()
    updated = models.DateTimeField()

    class Meta:
        ordering = ['-created']


class AdventureRunStep(models.Model):
    club_path = models.CharField(max_length=200, null=True)
    run = models.ForeignKey(
        'AdventureRun', on_delete=models.CASCADE
    )
    order = models.IntegerField()
    prompt_text = models.CharField(max_length=500, null=True)
    choice_label = models.CharField(max_length=200, null=True)

    class Meta:
        ordering = ['run', 'order']


class DowntimeAction(models.Model):
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    cost = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    start_date = models.DateField(blank=True, null=True)
    end_date = models.DateField(blank=True, null=True)
    club = models.ForeignKey(
        'Club', on_delete=models.CASCADE, related_name='downtime_actions'
    )

    class Meta:
        ordering = ['name']


class PlayerCharacter(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='+'
    )
    character = models.CharField(max_length=200)

    class Meta:
        ordering = ['character']


class Club(models.Model):
    name = models.CharField(max_length=200)

    class Meta:
        ordering = ['name']


class Item(models.Model):
    name = models.CharField(max_length=200)
    rarity = models.CharField(max_length=20, default='common')

    class Meta:
        ordering = ['name']


class Gate(models.Model):
    item = models.ForeignKey('Item', on_delete=models.CASCADE, related_name='gate_items')
    tag = models.ForeignKey('Tag', on_delete=models.CASCADE, related_name='+')
    ability = models.ForeignKey('Ability', on_delete=models.CASCADE, related_name='+')

    class Meta:
        unique_together = ('item', 'tag')
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    models.Q(gate_kind='item') & models.Q(gate_item_id__isnull=False) &
                    models.Q(gate_tag_id__isnull=True) & models.Q(gate_ability__isnull=True)
                ),
                name='gate_item_valid'
            ),
            models.CheckConstraint(
                condition=models.Q(
                    models.Q(gate_kind='tag') & models.Q(gate_tag_id__isnull=False) &
                    models.Q(gate_item_id__isnull=True) & models.Q(gate_ability__isnull=True)
                ),
                name='gate_tag_valid'
            ),
            models.CheckConstraint(
                condition=models.Q(
                    models.Q(gate_kind='ability') &
                    models.Q(gate_ability__isnull=False) &
                    models.Q(gate_min__gte=1) &
                    models.Q(gate_min__lte=30) &
                    models.Q(gate_item_id__isnull=True) &
                    models.Q(gate_tag_id__isnull=True)
                ),
                name='gate_ability_valid'
            )
        ]

    class Meta:
        abstract = True


class ItemGate(models.Model):
    item = models.ForeignKey('Item', on_delete=models.CASCADE, related_name='gate_items')
    tag = models.ForeignKey('Tag', on_delete=models.CASCADE, related_name='+')
    ability = models.ForeignKey('Ability', on_delete=models.CASCADE, related_name='+')

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    models.Q(gate_kind='item') & models.Q(gate_item_id__isnull=False) &
                    models.Q(gate_tag_id__isnull=True) & models.Q(gate_ability__isnull=True)
                ),
                name='gate_item_valid'
            ),
            models.CheckConstraint(
                condition=models.Q(
                    models.Q(gate_kind='tag') & models.Q(gate_tag_id__isnull=False) &
                    models.Q(gate_item_id__isnull=True) & models.Q(gate_ability__isnull=True)
                ),
                name='gate_tag_valid'
            ),
            models.CheckConstraint(
                condition=models.Q(
                    models.Q(gate_kind='ability') &
                    models.Q(gate_ability__isnull=False) &
                    models.Q(gate_min__gte=1) &
                    models.Q(gate_min__lte=30) &
                    models.Q(gate_item_id__isnull=True) &
                    models.Q(gate_tag_id__isnull=True)
                ),
                name='gate_ability_valid'
            )
        ]

    class Meta:
        abstract = True


class Ability(models.Model):
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ['name']


class Tag(models.Model):
    name = models.CharField(max_length=50)

    class Meta:
        ordering = ['name']


class ItemKind(models.TextChoices):
    ITEM = 'item', 'Item'
    TAG = 'tag', 'Tag'
    ABILITY = 'ability', 'Ability'


class Downtime(models.Model):
    club_path = models.CharField(max_length=200, null=True)
    action = models.ForeignKey(
        'DowntimeAction', on_delete=models.CASCADE, related_name='+'
    )
    label = models.CharField(max_length=200)
    weight = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    coins = models.IntegerField(default=0, validators=[MinValueValidator(0)])
    order = models.PositiveIntegerField(default=0)
    outcome = models.ForeignKey(
        'AdventureOutcome', on_delete=models.SET_NULL, null=True, related_name='+'
    )
    shown = models.BooleanField(default=True)

    class Meta:
        ordering = ['order']


# Adventure contract models
class AdventurePrompt(models.Model):
    club_path = models.CharField(max_length=200, null=True)
    action = models.ForeignKey(
        'DowntimeAction', on_delete=models.SET_NULL, null=True
    )
    text = models.TextField(null=True)
    order = models.IntegerField()
    is_root = models.BooleanField()

    class Meta:
        ordering = ['order']


class AdventureChoice(models.Model):
    club_path = models.CharField(max_length=200, null=True)
    prompt = models.ForeignKey(
        'AdventurePrompt', on_delete=models.SET_NULL, null=True
    )
    label = models.CharField(max_length=200, null=True)
    hint = models.CharField(max_length=200, null=True)
    order = models.IntegerField()
    gate_kind = models.CharField(max_length=10, null=True)
    gate_item_id = models.IntegerField(null=True)
    gate_tag_id = models.IntegerField(null=True)
    gate_ability = models.CharField(max_length=100, null=True)
    gate_min = models.SmallIntegerField(null=True)
    next_prompt = models.ForeignKey(
        'AdventurePrompt', on_delete=models.SET_NULL, null=True
    )
    outcome = models.ForeignKey(
        'AdventureOutcome', on_delete=models.SET_NULL, null=True
    )

    class Meta:
        ordering = ['order']


class AdventureOutcome(models.Model):
    club_path = models.CharField(max_length=200, null=True)
    action = models.ForeignKey(
        'DowntimeAction', on_delete=models.SET_NULL, null=True
    )
    text = models.TextField()
    weight = models.IntegerField()
    order = models.IntegerField()

    class Meta:
        ordering = ['order']


class AdventureRun(models.Model):
    club_path = models.CharField(max_length=200, null=True)
    character = models.ForeignKey(
        'PlayerCharacter', on_delete=models.PROTECT
    )
    action = models.ForeignKey(
        'DowntimeAction', on_delete=models.PROTECT
    )
    current_prompt = models.ForeignKey(
        'AdventurePrompt', on_delete=models.SET_NULL, null=True
    )
    result = models.ForeignKey(
        'DowntimeResult', on_delete=models.SET_NULL, null=True
    )
    created = models.DateTimeField()
    updated = models.DateTimeField()

    class Meta:
        ordering = ['-created']


class AdventureRunStep(models.Model):
    club_path = models.CharField(max_length=200, null=True)
    run = models.ForeignKey(
        'AdventureRun', on_delete=models.CASCADE
    )
    order = models.IntegerField()
    prompt_text = models.CharField(max_length=500, null=True)
    choice_label = models.CharField(max_length=200, null=True)

    class Meta:
        ordering = ['run', 'order']