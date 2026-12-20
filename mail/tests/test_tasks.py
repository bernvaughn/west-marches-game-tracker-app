from threading import Event, current_thread
from unittest.mock import patch

import pytest
from django.tasks import default_task_backend, task
from django.tasks.base import TaskResultStatus

from mail.models import EmailMessage
from mail.sending import schedule_send
from mail.tasks import send_message_task


@pytest.fixture
def message(club):
    return EmailMessage.objects.create(
        club=club,
        kind="welcome",
        to_address="to@test.com",
        subject="Test",
        status=EmailMessage.Status.QUEUED,
    )


@pytest.mark.story("U799")
@pytest.mark.django_db
def test_schedule_send_enqueues_only_after_commit(message, django_capture_on_commit_callbacks):
    default_task_backend.clear()
    try:
        with django_capture_on_commit_callbacks(execute=True):
            schedule_send(message)
            assert default_task_backend.results == []

        (result,) = default_task_backend.results
        assert result.task.func is send_message_task.func
        assert result.args == [message.pk]
    finally:
        default_task_backend.clear()


@pytest.mark.story("U799")
@pytest.mark.django_db
def test_send_message_task_sends_message(message):
    with patch("mail.sending.send_message") as send:
        send_message_task.call(message.pk)

    send.assert_called_once_with(message)


@pytest.mark.story("U799")
@pytest.mark.django_db
def test_send_message_task_ignores_missing_message(message):
    message_id = message.pk
    message.delete()

    with patch("mail.sending.send_message") as send:
        send_message_task.call(message_id)

    send.assert_not_called()


@task
def worker_is_daemon():
    return current_thread().daemon


@pytest.mark.story("U799")
def test_thread_backend_runs_task_and_closes_connections(settings):
    settings.TASKS = {"default": {"BACKEND": "mail.task_backends.ThreadBackend"}}
    cleaned_up = Event()

    with patch("mail.task_backends.connections.close_all", side_effect=cleaned_up.set) as close:
        result = worker_is_daemon.enqueue()
        assert cleaned_up.wait(timeout=2)

    close.assert_called_once_with()
    assert result.status == TaskResultStatus.SUCCESSFUL
    assert result.return_value is True
