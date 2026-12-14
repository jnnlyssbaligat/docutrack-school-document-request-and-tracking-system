from django.urls import path

from .consumers import PortalUpdatesConsumer

websocket_urlpatterns = [
    path("ws/portal/updates/", PortalUpdatesConsumer.as_asgi()),
]
