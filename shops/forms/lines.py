from django import forms

from shops.greetings import BUILT_IN, KEEPER, LOW_STOCK_AT
from shops.models import Shop

MAX_ROWS = 10
MAX_ROW_LENGTH = 120
LINE_FIELDS = ("lines_sale", "lines_low_stock", "lines_return", "lines_first")
CASE_BY_FIELD = {
    "lines_sale": "sale",
    "lines_low_stock": "low_stock",
    "lines_return": "return",
    "lines_first": "first",
}
LIMITS = (
    f" Up to {MAX_ROWS} lines, one per row, up to {MAX_ROW_LENGTH} characters each."
    " Leave empty to use the built-in lines."
)
HELP = {
    "lines_sale": "Shows right after a player buys or sells here. Comes first.",
    "lines_low_stock": (
        f"Shows when an item or enchantment has 1 to {LOW_STOCK_AT} left, unless there was a sale."
    ),
    "lines_return": "Shows when the character visited this shop on an earlier day.",
    "lines_first": "Shows on a first visit, and when no character is selected.",
}


def line_cases(form, shop):
    """Each box with its built-in lines, in the order the shop page picks them."""
    keeper = shop.keeper_name or "the shopkeeper"
    return [
        {
            "field": form[name],
            "built_in": [line.replace(KEEPER, keeper) for line in BUILT_IN[CASE_BY_FIELD[name]]],
        }
        for name in LINE_FIELDS
    ]


class ShopLinesForm(forms.ModelForm):
    class Meta:
        model = Shop
        fields = list(LINE_FIELDS)
        labels = {
            "lines_sale": "After a sale",
            "lines_low_stock": "Low stock",
            "lines_return": "Return visit",
            "lines_first": "First visit",
        }
        widgets = {name: forms.Textarea(attrs={"rows": 4}) for name in LINE_FIELDS}
        help_texts = {name: HELP[name] + LIMITS for name in LINE_FIELDS}

    def _clean_rows(self, name):
        rows = [row.strip() for row in (self.cleaned_data.get(name) or "").splitlines()]
        rows = [row for row in rows if row]
        if len(rows) > MAX_ROWS:
            raise forms.ValidationError(f"Write up to {MAX_ROWS} lines.")
        for number, row in enumerate(rows, start=1):
            if len(row) > MAX_ROW_LENGTH:
                raise forms.ValidationError(
                    f"Line {number} is longer than {MAX_ROW_LENGTH} characters."
                )
        return "\n".join(rows)

    def clean_lines_first(self):
        return self._clean_rows("lines_first")

    def clean_lines_return(self):
        return self._clean_rows("lines_return")

    def clean_lines_sale(self):
        return self._clean_rows("lines_sale")

    def clean_lines_low_stock(self):
        return self._clean_rows("lines_low_stock")
