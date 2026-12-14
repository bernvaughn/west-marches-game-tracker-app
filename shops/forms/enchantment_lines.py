from django import forms

from items.models import Enchantment
from shops.forms.manage import PERCENT
from shops.models import ShopEnchantment


class _LineFieldsMixin:
    def _setup_fields(self):
        self.fields["quantity"].help_text = "Leave blank for unlimited."
        for name in ("sell_percent", "buy_percent"):
            self.fields[name].validators.extend(PERCENT)
            self.fields[name].help_text = "Leave blank to use the shop default."


class _EnchantmentChoice(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        rarity = f" ({obj.get_rarity_display()})" if obj.rarity else ""
        return f"{obj.name_pattern}{rarity}"


class EnchantmentLineAddForm(_LineFieldsMixin, forms.ModelForm):
    enchantment = _EnchantmentChoice(queryset=Enchantment.objects.none())

    class Meta:
        model = ShopEnchantment
        fields = ["enchantment", "quantity", "sell_percent", "buy_percent"]

    def __init__(self, *args, shop, **kwargs):
        super().__init__(*args, **kwargs)
        self.shop = shop
        self.fields["enchantment"].queryset = Enchantment.objects.for_club(shop.club).filter(
            retired=False
        )
        self._setup_fields()

    def clean(self):
        cleaned = super().clean()
        enchantment = cleaned.get("enchantment")
        if (
            enchantment is not None
            and ShopEnchantment.objects.filter(shop=self.shop, enchantment=enchantment).exists()
        ):
            raise forms.ValidationError("This shop already has a line for this enchantment.")
        return cleaned


class EnchantmentLineEditForm(_LineFieldsMixin, forms.ModelForm):
    class Meta:
        model = ShopEnchantment
        fields = ["quantity", "sell_percent", "buy_percent"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._setup_fields()
