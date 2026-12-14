from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .models import PortalProfile


@database_sync_to_async
def _portal_identity(user_id):
    return (
        PortalProfile.objects.filter(
            user_id=user_id,
            role__in=("student", "registrar"),
        )
        .values("pk", "role")
        .first()
    )


class PortalUpdatesConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return

        identity = await _portal_identity(user.pk)
        if not identity:
            await self.close(code=4403)
            return

        if identity["role"] == "student":
            self.group_name = f"student_{identity['pk']}"
        else:
            self.group_name = "registrar_updates"

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        group_name = getattr(self, "group_name", None)
        if group_name:
            await self.channel_layer.group_discard(group_name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        await self.close(code=1008)

    async def request_update(self, event):
        await self.send_json({
            "event": "request.updated",
            "ref": event["ref"],
            "status": event["status"],
            "changed_at": event["changed_at"],
        })
