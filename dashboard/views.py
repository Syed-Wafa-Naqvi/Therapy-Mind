from __future__ import annotations
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render, redirect
from accounts.models import UserProfile, UserWellnessTest
from subscriptions.models import UserSubscription
from doctors.models import Booking
from chatbot.models import TherapySession, ChatMessage
from .models import MoodLog
from django.db.models import Count
from datetime import timedelta
from django.utils import timezone
import json


def _get_profile(user):
    try:
        return UserProfile.objects.get(user=user)
    except UserProfile.DoesNotExist:
        return None


@login_required
def index(request: HttpRequest) -> HttpResponse:
    profile = _get_profile(request.user)
    subscription = None
    prompts_left = None
    if profile:
        subscription = UserSubscription.objects.filter(user=request.user, active=True).first()
        prompts_left = profile.prompts_left_today

    # Wellness test data
    wellness_test = None
    wellness_score = None
    wellness_concerns = []
    try:
        wellness_test = UserWellnessTest.objects.get(user=request.user)
        wellness_score = wellness_test.get_wellness_score()
        wellness_concerns = [concern.replace('_', ' ').title() for concern in wellness_test.get_key_concerns()]
    except UserWellnessTest.DoesNotExist:
        pass

    # Session stats
    total_sessions = TherapySession.objects.filter(user=request.user).count()
    completed_sessions = TherapySession.objects.filter(user=request.user, end_time__isnull=False).count()

    # Recent activity
    last_30_days = timezone.now() - timedelta(days=30)
    sessions_last_month = TherapySession.objects.filter(
        user=request.user,
        start_time__gte=last_30_days
    ).count()

    upcoming_booking = Booking.objects.filter(user=request.user, scheduled_time__gte=timezone.now()).order_by("scheduled_time").first()
    recent_sessions = TherapySession.objects.filter(user=request.user).order_by("-start_time")[:5]
    mood_logs = MoodLog.objects.filter(user=request.user).order_by("-date")[:7]

    # Mood log data for chart (last 7 days)
    mood_chart_data = json.dumps({
        'dates': [log.date.strftime('%b %d') for log in reversed(mood_logs)],
        'scores': [log.mood_score for log in reversed(mood_logs)]
    })

    ctx = {
        "profile": profile,
        "subscription": subscription,
        "prompts_left": prompts_left,
        "upcoming_booking": upcoming_booking,
        "recent_sessions": recent_sessions,
        "mood_logs": mood_logs,
        "wellness_test": wellness_test,
        "wellness_score": wellness_score,
        "wellness_concerns": wellness_concerns,
        "total_sessions": total_sessions,
        "completed_sessions": completed_sessions,
        "sessions_last_month": sessions_last_month,
        "mood_chart_data": mood_chart_data,
    }
    return render(request, "dashboard/index.html", ctx)


from django.views.decorators.http import require_POST


@login_required
@require_POST
def add_mood_log(request: HttpRequest) -> HttpResponse:
    try:
        score = int(request.POST.get("mood_score", "0"))
    except ValueError:
        score = 0
    note = request.POST.get("note", "").strip()
    if 1 <= score <= 10:
        MoodLog.objects.create(user=request.user, mood_score=score, note=note)
    return redirect("dashboard:index")
