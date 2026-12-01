"""Background jobs for the accounts app.

Broadcast notifications are written once in the admin and copied to every
account here, so a large user list never holds up the admin save. The queue
backend is pluggable through Django's ``TASKS`` setting — the project default
runs the task immediately after the transaction commits, and a real worker
backend can be dropped in without changing this code.
"""

from django.db import transaction
from django.tasks import task

from .models import Notification, NotificationKind, User


@task
def fanout_broadcast(notification_id: int) -> int:
    """Copy an admin broadcast to every user. Returns the number delivered."""
    with transaction.atomic():
        source = (
            Notification.objects.select_for_update()
            .filter(pk=notification_id, kind=NotificationKind.BROADCAST)
            .first()
        )
        if source is None or source.broadcast_sent:
            return 0

        copies = [
            Notification(
                recipient_id=user.pk,
                kind=NotificationKind.BROADCAST,
                title=source.title,
                body=source.body,
                title_fr=source.title_fr,
                body_fr=source.body_fr,
                title_ar=source.title_ar,
                body_ar=source.body_ar,
                is_read=False,
            )
            for user in User.objects.all().only("pk").iterator()
        ]
        Notification.objects.bulk_create(copies, batch_size=500)
        source.broadcast_sent = True
        source.save(update_fields=["broadcast_sent"])
        return len(copies)
