import os
from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.auth import AuthMiddlewareStack

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "therapymind.settings")

django_asgi_app = get_asgi_application()

import chatbot.routing  # noqa: E402  (import after settings)

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": AuthMiddlewareStack(
            URLRouter(
                chatbot.routing.websocket_urlpatterns
            )
        ),
    }
)
