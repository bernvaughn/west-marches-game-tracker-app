import pytest
from django.http import HttpResponse
from django.test import RequestFactory

from core import request_memo as rm
from items.models import Item, ItemTag

pytestmark = pytest.mark.story("U549")


def run(method, view):
    request = getattr(RequestFactory(), method)("/")
    return rm.RequestMemoMiddleware(view)(request)


def counter():
    calls = []

    def compute():
        calls.append(1)
        return len(calls)

    return calls, compute


def test_no_memo_calls_every_time():
    calls, compute = counter()
    assert not rm.is_active()
    rm.memo("k", compute)
    rm.memo("k", compute)
    assert len(calls) == 2


@pytest.mark.parametrize("method", ["get", "head"])
def test_get_and_head_compute_once_per_key(method):
    calls, compute = counter()

    def view(request):
        assert rm.is_active()
        assert rm.memo("a", compute) == rm.memo("a", compute)
        rm.memo("b", compute)
        return HttpResponse()

    run(method, view)
    assert len(calls) == 2


def test_none_is_cached():
    calls = []

    def view(request):
        for _ in range(3):
            rm.memo("n", lambda: calls.append(1))
        return HttpResponse()

    run("get", view)
    assert len(calls) == 1


def test_post_computes_every_time():
    calls, compute = counter()

    def view(request):
        assert not rm.is_active()
        rm.memo("a", compute)
        rm.memo("a", compute)
        return HttpResponse()

    run("post", view)
    assert len(calls) == 2


def test_off_after_response_and_after_error():
    run("get", lambda request: HttpResponse())
    assert not rm.is_active()

    def boom(request):
        raise RuntimeError

    with pytest.raises(RuntimeError):
        run("get", boom)
    assert not rm.is_active()


def test_failed_compute_is_not_stored():
    def view(request):
        with pytest.raises(ValueError):
            rm.memo("x", lambda: (_ for _ in ()).throw(ValueError()))
        assert rm.memo("x", lambda: 5) == 5
        return HttpResponse()

    run("get", view)


def test_decorator_caches_and_wraps():
    calls = []

    @rm.request_memo(lambda a: ("double", a))
    def double(a):
        calls.append(a)
        return a * 2

    assert double.__name__ == "double"
    assert double.__wrapped__

    def view(request):
        assert double(2) == double(2) == 4
        double(3)
        return HttpResponse()

    run("get", view)
    assert calls == [2, 3]


def _after_write(write):
    seen = []

    def view(request):
        rm.memo("a", lambda: 1)
        write()
        seen.append(rm.memo("a", lambda: 2))
        return HttpResponse()

    run("get", view)
    return seen[0]


@pytest.mark.django_db
def test_save_clears(club):
    club.name = "Renamed"
    assert _after_write(club.save) == 2


@pytest.mark.django_db
def test_delete_clears(club):
    assert _after_write(club.delete) == 2


@pytest.mark.django_db
def test_m2m_clears(club):
    item = Item.objects.create(club=club, name="Rope")
    tag = ItemTag.objects.create(club=club, name="tool")
    assert _after_write(lambda: item.tags.add(tag)) == 2


@pytest.mark.django_db
def test_middleware_position_and_real_request(settings, client):
    mw = settings.MIDDLEWARE
    auth = mw.index("django.contrib.auth.middleware.AuthenticationMiddleware")
    assert mw[auth + 1] == "core.request_memo.RequestMemoMiddleware"
    assert client.get("/", follow=True).status_code == 200
    assert not rm.is_active()
