from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator

from shops.models import ShopEnchantment


class EnchantmentLineAddForm(forms.ModelForm):
    class Meta:
        model = ShopEnchantment
        fields = ["enchantment", "quantity", "sell_percent", "buy_percent"]
        widgets = {
            "quantity": forms.NumberInput(attrs={"placeholder": "Leave blank for unlimited."}),
            "sell_percent": forms.NumberInput(attrs={"placeholder": "Leave blank to use the shop default."}),
            "buy_percent": forms.NumberInput(attrs={"placeholder": "Leave blank to use the shop default."}),
        }

    def __init__(self, *args, shop=None, **kwargs):
        super().__init__(*args, **kwargs)
        if shop is not None:
            self.fields["enchantment"].queryset = (
                Enchantment.objects
                .for_club(shop.club)
                .filter(retired=False)
                .order_by("name_pattern")
            )
            # Use label_from_instance for better display
            self.fields["enchantment"].label_from_instance = lambda obj: f"{obj.name_pattern} ({obj.get_rarity_display()})"

    def clean(self):
        cleaned = super().clean()
        enchantment = cleaned.get("enchantment")
        shop = self.instance.shop if hasattr(self.instance, "shop") else (self.cleaned_data.get("shop") or (self.instance.shop if self.instance.pk else None))
        if enchantment and shop:
            if ShopEnchantment.objects.filter(shop=shop, enchantment=enchantment).exists():
                raise ValidationError("This shop already has a line for this enchantment.")
        return cleaned


class EnchantmentLineEditForm(forms.ModelForm):
    class Meta:
        model = ShopEnchantment
        fields = ["quantity", "sell_percent", "buy_percent"]
        widgets = {
            "quantity": forms.NumberInput(attrs={"placeholder": "Leave blank for unlimited."}),
            "sell_percent": forms.NumberInput(attrs={"placeholder": "Leave blank to use the shop default."}),
            "buy_percent": forms.NumberInput(attrs={"placeholder": "Leave blank to use the shop default."}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)