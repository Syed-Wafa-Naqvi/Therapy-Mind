from __future__ import annotations
from django.conf import settings
from django.db import models


class UserSubscription(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    plan = models.ForeignKey("accounts.SubscriptionPlan", on_delete=models.CASCADE)
    start_date = models.DateTimeField(auto_now_add=True)
    active = models.BooleanField(default=True)
    sessions_remaining = models.IntegerField(null=True, blank=True)

    def __str__(self) -> str:
        return f"{self.user} -> {self.plan.name}"
