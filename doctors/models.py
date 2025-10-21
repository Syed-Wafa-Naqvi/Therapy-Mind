from __future__ import annotations
from django.conf import settings
from django.db import models


class Doctor(models.Model):
    name = models.CharField(max_length=120)
    speciality = models.CharField(max_length=120, blank=True)
    language = models.CharField(max_length=50, blank=True)
    available_slots = models.JSONField(default=list, blank=True)
    video_call_fee = models.DecimalField(max_digits=7, decimal_places=2, default=50.00, help_text="Fee for video calls")
    audio_call_fee = models.DecimalField(max_digits=7, decimal_places=2, default=30.00, help_text="Fee for audio calls")
    bio = models.TextField(blank=True, help_text="Doctor's biography")
    source_url = models.URLField(blank=True)

    def __str__(self) -> str:
        return f"{self.name} — {self.speciality} ({self.language})"


class Booking(models.Model):
    CALL_CHOICES = (("video", "Video"), ("audio", "Audio"))
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    call_type = models.CharField(max_length=10, choices=CALL_CHOICES)
    scheduled_time = models.DateTimeField()
    zoom_link = models.URLField()
    price = models.DecimalField(max_digits=7, decimal_places=2)

    def __str__(self) -> str:
        return f"{self.user} -> {self.doctor} @ {self.scheduled_time} ({self.call_type})"
