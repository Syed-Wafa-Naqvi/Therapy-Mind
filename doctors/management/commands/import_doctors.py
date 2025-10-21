from __future__ import annotations
import json
import sys
from pathlib import Path
from django.core.management.base import BaseCommand
from doctors.models import Doctor

DATA_URL = "https://pakathon2025.vercel.app/resources/therapist-finder-prototype.json"

class Command(BaseCommand):
    help = "Import doctors from prototype dataset"

    def handle(self, *args, **options):
        import requests
        try:
            resp = requests.get(DATA_URL, timeout=20)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            self.stderr.write(self.style.ERROR(f"Failed to fetch dataset: {e}"))
            return
        created = 0
        for item in data:
            name = item.get("name") or "Unknown"
            speciality = item.get("speciality") or item.get("specialty") or "Therapist"
            language = item.get("language") or "English"
            slots = item.get("available_slots") or []
            price = item.get("price") or 0
            source_url = item.get("source_url") or ""
            Doctor.objects.update_or_create(
                name=name,
                defaults={
                    "speciality": speciality,
                    "language": language,
                    "available_slots": slots,
                    "price": price,
                    "source_url": source_url,
                },
            )
            created += 1
        self.stdout.write(self.style.SUCCESS(f"Imported/updated {created} doctors"))
