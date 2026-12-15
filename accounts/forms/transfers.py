from django import forms


class TransferOfferForm(forms.Form):
    email = forms.EmailField(
        label="New owner's email",
        help_text="They need an account on the Plus plan or above.",
    )
