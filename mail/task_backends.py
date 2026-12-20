from threading import Thread

from django.db import connections
from django.tasks.backends.immediate import ImmediateBackend
from django.tasks.base import TaskResult, TaskResultStatus
from django.utils.crypto import get_random_string


class ThreadBackend(ImmediateBackend):
    """Run production tasks in daemon threads until Django ships a worker backend.

    Reuse ImmediateBackend's private _execute_task API for signals and results.
    """

    def enqueue(self, task, args, kwargs):
        self.validate_task(task)
        result = TaskResult(
            task=task,
            id=get_random_string(32),
            status=TaskResultStatus.READY,
            enqueued_at=None,
            started_at=None,
            last_attempted_at=None,
            finished_at=None,
            args=args,
            kwargs=kwargs,
            backend=self.alias,
            errors=[],
            worker_ids=[],
        )
        Thread(target=self._run, args=(result,), daemon=True).start()
        return result

    def _run(self, result):
        try:
            self._execute_task(result)
        finally:
            connections.close_all()
