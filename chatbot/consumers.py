from __future__ import annotations
import json
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from channels.db import database_sync_to_async
from django.utils import timezone
from .models import TherapySession, ChatMessage


class ChatConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope.get("user")
        if not getattr(user, "is_authenticated", False):
            await self.close()
            return
        await self.accept()
        self.session = await self._get_or_create_session(user.id)

    async def receive_json(self, content, **kwargs):
        user = self.scope.get("user")
        if not getattr(user, "is_authenticated", False):
            await self.close()
            return
        text = (content or {}).get("text", "").strip()
        if not text:
            await self.send_json({"ok": False, "error": "Empty message"})
            return
        # Save user message
        await database_sync_to_async(ChatMessage.objects.create)(session=self.session, sender="user", text=text)
        # Simple echo style fallback for streaming prototype
        bot_text = {
            "greeting": f"Hi {user.first_name or user.username}, I'm here with you.",
            "line1": "I can sense how challenging this feels.",
            "line2": "We can take this one step at a time.",
            "question": "Could you share a bit more about what's weighing on you today?",
        }
        full = f"{bot_text['greeting']}\n{bot_text['line1']}\n{bot_text['line2']}\n{bot_text['question']}"
        await database_sync_to_async(ChatMessage.objects.create)(session=self.session, sender="Therapy Mind", text=full)
        await self.send_json({"ok": True, "Therapy Mind": full})

    async def disconnect(self, code):
        if hasattr(self, "session") and self.session and not self.session.end_time:
            session = self.session
            session.end_time = timezone.now()
            await database_sync_to_async(session.save)(update_fields=["end_time"])

    async def _get_or_create_session(self, user_id):
        @database_sync_to_async
        def get_or_create():
            session = TherapySession.objects.filter(user_id=user_id, end_time__isnull=True).order_by("-start_time").first()
            if not session:
                session = TherapySession.objects.create(user_id=user_id, session_type="chat")
            return session
        return await get_or_create()
