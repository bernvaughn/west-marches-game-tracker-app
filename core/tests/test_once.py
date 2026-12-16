import pytest
from django.contrib.auth.models import AnonymousUser
from django.db import transaction
from django.template import Context, Template
from django.test import RequestFactory

from accounts.models import User
from core.models import UsedFormToken
from core.once import DuplicateSubmit, new_once_token, use_once_token

pytestmark = pytest.mark.story("U440")


def _user(email):
    return User.objects.create_user(email=email, password="pw-12345-abc")


def _request(user, token=None):
    data = {} if token is None else {"once_token": token}
    request = RequestFactory().post("/x/", data)
    request.user = user
    return request


@pytest.mark.django_db
def test_second_use_raises_and_keeps_one_row():
    user = _user("a@example.com")
    with transaction.atomic():
        use_once_token(_request(user, "tok1"))
    with pytest.raises(DuplicateSubmit):
        with transaction.atomic():
            use_once_token(_request(user, "tok1"))
    assert UsedFormToken.objects.count() == 1


@pytest.mark.django_db
def test_same_token_for_another_user_is_accepted():
    a, b = _user("a@example.com"), _user("b@example.com")
    with transaction.atomic():
        use_once_token(_request(a, "tok1"))
        use_once_token(_request(b, "tok1"))
    assert UsedFormToken.objects.count() == 2


@pytest.mark.django_db
@pytest.mark.parametrize("token", [None, "", "   "])
def test_blank_token_records_nothing(token):
    user = _user("a@example.com")
    with transaction.atomic():
        use_once_token(_request(user, token))
    assert UsedFormToken.objects.count() == 0


@pytest.mark.django_db
def test_anonymous_user_records_nothing():
    with transaction.atomic():
        use_once_token(_request(AnonymousUser(), "tok1"))
    assert UsedFormToken.objects.count() == 0


@pytest.mark.django_db
def test_rollback_frees_the_token():
    user = _user("a@example.com")
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            use_once_token(_request(user, "tok1"))
            raise RuntimeError("write failed")
    assert UsedFormToken.objects.count() == 0
    with transaction.atomic():
        use_once_token(_request(user, "tok1"))
    assert UsedFormToken.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_outside_atomic_asserts():
    user = _user("a@example.com")
    with pytest.raises(AssertionError):
        use_once_token(_request(user, "tok1"))


@pytest.mark.django_db
def test_overlong_token_is_a_duplicate_not_a_500():
    user = _user("a@example.com")
    with pytest.raises(DuplicateSubmit):
        with transaction.atomic():
            use_once_token(_request(user, "x" * 65))
    assert UsedFormToken.objects.count() == 0


def test_new_once_token_is_32_chars_and_unique():
    first, second = new_once_token(), new_once_token()
    assert len(first) == len(second) == 32
    assert first != second


def test_tag_renders_two_different_hidden_inputs():
    html = Template("{% load once %}{% once_token %}{% once_token %}").render(Context())
    assert html.count('type="hidden" name="once_token"') == 2
    values = [part.split('"')[0] for part in html.split('value="')[1:]]
    assert len(values) == 2 and values[0] != values[1]
    assert all(len(v) == 32 for v in values)


@pytest.mark.django_db
def test_deleting_the_user_deletes_the_tokens():
    user = _user("a@example.com")
    with transaction.atomic():
        use_once_token(_request(user, "tok1"))
    user.delete()
    assert UsedFormToken.objects.count() == 0
