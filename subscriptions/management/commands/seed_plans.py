from __future__ import annotations
from django.core.management.base import BaseCommand
from accounts.models import SubscriptionPlan
from decimal import Decimal


class Command(BaseCommand):
    help = "Seed default subscription plans"

    def handle(self, *args, **options):
        plans = [
            ("Free", Decimal("0.00"), 5, 1),
            ("Basic", Decimal("5.00"), 30, 7),
            ("Standard", Decimal("10.00"), 100, 7),
            ("Premium", Decimal("20.00"), 200, 7),
        ]
        for name, price, prompts, sessions in plans:
            SubscriptionPlan.objects.update_or_create(
                name=name,
                defaults={
                    "price": price,
                    "prompts_per_day": prompts,
                    "sessions_count": sessions,
                },
            )
        self.stdout.write(self.style.SUCCESS("Plans seeded."))
