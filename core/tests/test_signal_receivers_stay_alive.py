"""A weakly connected signal receiver defined inside a function can die early."""

import gc
import weakref

import pytest
from django.dispatch import Signal
from django.utils import inspect as django_inspect

pytestmark = [pytest.mark.story("U234"), pytest.mark.story("U235")]


def _signals():
    # type() avoids the __class__ proxy of lazy objects, which can resolve URLs.
    return [o for o in gc.get_objects() if issubclass(type(o), Signal)]


def _weak_receivers(signal):
    for receiver in list(signal.receivers):
        ref = receiver[1]
        if isinstance(ref, weakref.ReferenceType):
            yield ref


def _local_weak_receivers():
    bad = []
    for signal in _signals():
        for ref in _weak_receivers(signal):
            target = ref()
            if target is not None and "<locals>" in getattr(target, "__qualname__", ""):
                bad.append(target.__qualname__)
    return bad


def test_no_weak_receiver_is_defined_inside_a_function():
    assert _local_weak_receivers() == []


def test_guard_flags_a_local_weak_receiver():
    signal = Signal()

    def local_receiver(sender, **kwargs):
        pass

    signal.connect(local_receiver, weak=True)
    assert "local_receiver" in " ".join(
        t.__qualname__
        for r in _weak_receivers(signal)
        if (t := r()) is not None
        if "<locals>" in t.__qualname__
    )


def test_receivers_survive_clearing_django_function_cache():
    before = {id(s): len(s.receivers) for s in _signals()}
    django_inspect._get_func_parameters.cache_clear()
    gc.collect()
    for signal in _signals():
        if id(signal) in before:
            assert len(signal.receivers) >= before[id(signal)]
