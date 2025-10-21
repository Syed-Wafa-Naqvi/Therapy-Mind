from __future__ import annotations
from django.conf import settings
from django.db import models


class TherapySession(models.Model):
    SESSION_CHOICES = (
        ("chat", "Chat"),
        ("audio", "Audio"),
        ("video", "Video"),
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    session_type = models.CharField(max_length=10, choices=SESSION_CHOICES, default="chat")
    start_time = models.DateTimeField(auto_now_add=True)
    end_time = models.DateTimeField(null=True, blank=True)
    summary = models.TextField(blank=True)
    emergency_flag = models.BooleanField(default=False)

    def __str__(self) -> str:
        return f"{self.user} {self.session_type} @ {self.start_time}"


class ChatMessage(models.Model):
    SENDER_CHOICES = (("user", "User"), ("bot", "Bot"))
    session = models.ForeignKey(TherapySession, on_delete=models.CASCADE)
    sender = models.CharField(max_length=5, choices=SENDER_CHOICES)
    text = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.sender}: {self.text[:30]}"
