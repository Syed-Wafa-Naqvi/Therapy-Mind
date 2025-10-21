from django.contrib import admin
from .models import MoodLog


@admin.register(MoodLog)
class MoodLogAdmin(admin.ModelAdmin):
    list_display = ("user", "date", "mood_score")
    list_filter = ("date",)
