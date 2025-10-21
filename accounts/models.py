from __future__ import annotations
from django.conf import settings
from django.db import models
from django.utils import timezone
import uuid


class SubscriptionPlan(models.Model):
    name = models.CharField(max_length=50, unique=True)
    price = models.DecimalField(max_digits=6, decimal_places=2)
    prompts_per_day = models.PositiveIntegerField(default=0)
    sessions_count = models.PositiveIntegerField(default=0)

    def __str__(self) -> str:
        return f"{self.name} (${self.price})"


class UserProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    profile_pic = models.ImageField(upload_to="profiles/", blank=True, null=True)
    language_pref = models.CharField(max_length=2, choices=[("en", "English"), ("ur", "Urdu")], default="en")
    subscription = models.ForeignKey(SubscriptionPlan, on_delete=models.SET_NULL, null=True, blank=True)
    prompts_left_today = models.PositiveIntegerField(default=0)
    prompts_last_reset = models.DateField(null=True, blank=True)
    mood_stats = models.JSONField(default=dict, blank=True)

    # Email verification
    email_verified = models.BooleanField(default=False)
    verification_token = models.UUIDField(default=uuid.uuid4, editable=False, db_index=True)

    # Wellness test completed flag
    wellness_test_completed = models.BooleanField(default=False)

    def __str__(self) -> str:
        return f"Profile({self.user.username})"

    def reset_prompts_if_needed(self) -> None:
        today = timezone.now().date()
        if self.prompts_last_reset != today:
            # If has a subscription, reset to plan limit; otherwise, free tier gets 5 prompts
            if self.subscription:
                self.prompts_left_today = self.subscription.prompts_per_day
            else:
                self.prompts_left_today = 5
            self.prompts_last_reset = today
            self.save(update_fields=["prompts_left_today", "prompts_last_reset"])


class UserWellnessTest(models.Model):
    """10-Question Mental Wellness Test results"""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='wellness_test')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Questions (1-5 scale: 1=Never, 2=Rarely, 3=Sometimes, 4=Often, 5=Always)
    q1_emotionally_balanced = models.IntegerField(help_text="Do you feel emotionally balanced most of the time?")
    q2_anxious_overwhelmed = models.IntegerField(help_text="Do you often feel anxious, worried, or overwhelmed?")
    q3_focus_ability = models.IntegerField(help_text="Do you find it easy to focus on what you're doing?")
    q4_sleep_quality = models.IntegerField(help_text="Do you sleep well and wake up feeling fresh?")
    q5_self_confidence = models.IntegerField(help_text="Do you feel confident in yourself and your abilities?")
    q6_social_support = models.IntegerField(help_text="Do you have supportive people to talk to when you're upset?")
    q7_motivation = models.IntegerField(help_text="Do you feel motivated to do your daily tasks or goals?")
    q8_loneliness = models.IntegerField(help_text="Do you often feel lonely or disconnected from others?")
    q9_relaxation_time = models.IntegerField(help_text="Do you take time to relax, meditate, or enjoy peaceful moments?")
    q10_life_meaning = models.IntegerField(help_text="Do you feel that your life has meaning or direction?")

    def __str__(self) -> str:
        return f"Wellness Test - {self.user.username} ({self.created_at.date()})"

    def get_wellness_score(self) -> int:
        """Calculate overall wellness score (0-100)"""
        # Reverse score for negative questions (q2, q8)
        total = (
            self.q1_emotionally_balanced +
            (6 - self.q2_anxious_overwhelmed) +  # Reversed
            self.q3_focus_ability +
            self.q4_sleep_quality +
            self.q5_self_confidence +
            self.q6_social_support +
            self.q7_motivation +
            (6 - self.q8_loneliness) +  # Reversed
            self.q9_relaxation_time +
            self.q10_life_meaning
        )
        # Convert to 0-100 scale (max score is 50)
        return int((total / 50) * 100)

    def get_key_concerns(self) -> list:
        """Identify main areas of concern based on responses"""
        concerns = []

        if self.q2_anxious_overwhelmed >= 4:
            concerns.append("anxiety")
        if self.q8_loneliness >= 4:
            concerns.append("loneliness")
        if self.q1_emotionally_balanced <= 2:
            concerns.append("emotional_instability")
        if self.q4_sleep_quality <= 2:
            concerns.append("sleep_issues")
        if self.q5_self_confidence <= 2:
            concerns.append("low_confidence")
        if self.q7_motivation <= 2:
            concerns.append("low_motivation")
        if self.q10_life_meaning <= 2:
            concerns.append("lack_of_purpose")

        return concerns
