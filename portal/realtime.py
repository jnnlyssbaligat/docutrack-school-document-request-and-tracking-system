from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.utils import timezone


def publish_request_update(ref, student_profile_id, status):
    channel_layer = get_channel_layer()
    if channel_layer is None:
        raise RuntimeError("The default Channels channel layer is not configured.")

    event = {
        "type": "request_update",
        "ref": ref,
        "status": status,
        "changed_at": timezone.now().isoformat(),
    }
    async_to_sync(channel_layer.group_send)("registrar_updates", event)
    async_to_sync(channel_layer.group_send)(
        f"student_{student_profile_id}",
        event,
    )
