from django import forms

from shops.models import Shop

MAX_ROWS = 10
MAX_ROW_LENGTH = 120
LINE_FIELDS = ("lines_first", "lines_return", "lines_sale", "lines_low_stock")
HELP = "One line per row. Leave empty to use the built-in lines."


class ShopLinesForm(forms.ModelForm):
    class Meta:
        model = Shop
        fields = list(LINE_FIELDS)
        labels = {
            "lines_first": "First visit",
            "lines_return": "Return visit",
            "lines_sale": "After a sale",
            "lines_low_stock": "Low stock",
        }
        widgets = {name: forms.Textarea(attrs={"rows": 4}) for name in LINE_FIELDS}
        help_texts = {name: HELP for name in LINE_FIELDS}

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
