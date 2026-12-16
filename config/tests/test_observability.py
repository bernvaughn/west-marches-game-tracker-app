"""Tests for root logging."""

import copy
import io
import logging
import logging.config

import pytest

from config import settings as base_settings


@pytest.fixture
def applied_logging():
    root = logging.getLogger()
    transfer = logging.getLogger("mail.hooks_transfer")
    saved = (root.handlers[:], root.level, transfer.handlers[:], transfer.level, transfer.propagate)
    config = copy.deepcopy(base_settings.LOGGING)
    logging.config.dictConfig(config)
    stream = io.StringIO()
    next(h for h in root.handlers if h.get_name() == "console").setStream(stream)
    yield stream
    root.handlers[:] = saved[0]
    root.setLevel(saved[1])
    transfer.handlers[:] = saved[2]
    transfer.setLevel(saved[3])
    transfer.propagate = saved[4]


@pytest.mark.story("U446")
def test_logging_config():
    log = base_settings.LOGGING
    assert log["root"] == {"handlers": ["console"], "level": "WARNING"}
    transfer = log["loggers"]["mail.hooks_transfer"]
    assert transfer["level"] == "INFO"
    assert transfer["propagate"] is False


@pytest.mark.story("U446")
def test_warning_from_any_module_reaches_console_once(applied_logging):
    logging.getLogger("some.module").warning("something broke")
    logging.getLogger("some.module").info("just news")
    err = applied_logging.getvalue()
    assert err.count("something broke") == 1
    assert "just news" not in err


@pytest.mark.story("U446")
def test_transfer_warning_prints_once(applied_logging):
    logging.getLogger("mail.hooks_transfer").warning("transfer odd")
    assert applied_logging.getvalue().count("transfer odd") == 1
