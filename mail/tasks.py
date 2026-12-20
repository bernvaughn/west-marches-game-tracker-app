from django.tasks import task

from .models import EmailMessage


@task
def send_message_task(message_id: int) -> None:
    from . import sending

    try:
        message = EmailMessage.objects.get(pk=message_id)
    except EmailMessage.DoesNotExist:
        return

    sending.send_message(message)
