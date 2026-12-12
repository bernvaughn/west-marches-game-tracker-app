from django.db import models

class Item(models.Model):
    @property
    def sorted_tags(self):
        """Tags sorted by name, ignoring case.

        Uses the prefetch cache when the queryset was prefetched with
        ``prefetch_related("tags")``. Returns ``[]`` for an unsaved item
        (no pk), whose many-to-many relation cannot be used yet.
        """

        if self.pk is None:
            return []
        return sorted(self.tags.all(), key=lambda tag: tag.name.lower())

    def clean(self):
        """Validate item constraints including leaves_behind fields."""
        super().clean()
        
        # Validate leaves_behind constraints
        if self.leaves_behind:
            # Cannot leave behind self
            if self.leaves_behind_id == self.id:
                raise ValidationError({
                    'leaves_behind': "An item cannot leave behind itself."
                })
            
            # Cannot leave behind items from other clubs
            if self.leaves_behind.club_path != self.club_path:
                raise ValidationError({
                    'leaves_behind': "Can only leave behind items from the same club."
                })
            
            # Cannot leave behind retired items
            if self.leaves_behind.retired:
                raise ValidationError({
                    'leaves_behind': "Cannot leave behind retired items."
                })
            
            # Cannot leave behind items with quantity outside 1-99 range
            if not (1 <= self.leaves_behind_qty <= 99):
                raise ValidationError({
                    'leaves_behind_qty': "Quantity must be between 1 and 99."
                })
                
        # Validate quantity bounds
        if not (1 <= self.leaves_behind_qty <= 99):
            raise ValidationError({
                'leaves_behind_qty': "Quantity must be between 1 and 99."
            })