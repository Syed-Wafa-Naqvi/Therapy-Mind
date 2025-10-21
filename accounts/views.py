from __future__ import annotations
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.core.mail import send_mail
from django.conf import settings
from django.contrib import messages
from .models import UserProfile, UserWellnessTest
from django.urls import reverse
from .forms import EmailRequiredUserCreationForm, CustomAuthenticationForm


def login_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("dashboard:index")

    form = CustomAuthenticationForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.get_user()

        # Check if email is verified
        try:
            profile = UserProfile.objects.get(user=user)
            if not profile.email_verified:
                messages.error(
                    request,
                    "Please verify your email before logging in. Check your inbox for the verification link."
                )
                return render(request, "accounts/login.html", {"form": form})
        except UserProfile.DoesNotExist:
            # Create profile if doesn't exist
            profile = UserProfile.objects.create(user=user)
            if not profile.email_verified:
                messages.error(
                    request,
                    "Please verify your email before logging in. Check your inbox for the verification link."
                )
                return render(request, "accounts/login.html", {"form": form})

        login(request, user)
        messages.success(request, f"Welcome back, {user.username}!")
        return redirect("dashboard:index")

    return render(request, "accounts/login.html", {"form": form})


def signup_view(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("dashboard:index")
    form = EmailRequiredUserCreationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        profile = UserProfile.objects.create(user=user)

        # Send verification email
        verification_link = request.build_absolute_uri(
            reverse("accounts:verify_email", args=[profile.verification_token])
        )
        try:
            send_mail(
                subject="Verify Your TherapyMind Account",
                message=f"Hi {user.username},\n\nThank you for signing up for TherapyMind!\n\nPlease verify your email by clicking the link below:\n{verification_link}\n\nThis link will activate your account and allow you to access all features.\n\nBest regards,\nTherapyMind Team",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=False,
            )
            messages.success(request, "Account created successfully! Please check your email to verify your account before logging in.")
            return redirect("accounts:verification_pending")
        except Exception as e:
            print(f"Email send failed: {e}")
            messages.error(request, "Failed to send verification email. Please try again or contact support.")
            user.delete()  # Clean up the user if email fails
            return render(request, "accounts/signup.html", {"form": form})

    return render(request, "accounts/signup.html", {"form": form})


def logout_view(request: HttpRequest) -> HttpResponse:
    logout(request)
    return redirect("dashboard:index")


@login_required
def profile_view(request: HttpRequest) -> HttpResponse:
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == "POST":
        lang = request.POST.get("language_pref", profile.language_pref)
        profile.language_pref = lang
        if request.FILES.get("profile_pic"):
            profile.profile_pic = request.FILES["profile_pic"]
        # Optional: update name fields
        first_name = request.POST.get("first_name", request.user.first_name)
        last_name = request.POST.get("last_name", request.user.last_name)
        if first_name != request.user.first_name or last_name != request.user.last_name:
            request.user.first_name = first_name
            request.user.last_name = last_name
            request.user.save(update_fields=["first_name", "last_name"])
        profile.save()
    return render(request, "accounts/profile.html", {"profile": profile})


@login_required
def delete_account_view(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        user = request.user
        logout(request)
        user.delete()
        return redirect("login")
    return render(request, "accounts/delete.html")


def verify_email(request: HttpRequest, token: str) -> HttpResponse:
    """Verify user email via token"""
    try:
        profile = UserProfile.objects.get(verification_token=token)
        if profile.email_verified:
            messages.info(request, "Your email is already verified. You can log in now.")
            return redirect("accounts:login")

        profile.email_verified = True
        profile.save(update_fields=["email_verified"])
        messages.success(request, "Email verified successfully! You can now log in and access all features.")
        return redirect("accounts:login")
    except UserProfile.DoesNotExist:
        messages.error(request, "Invalid or expired verification link. Please contact support if you need help.")
        return redirect("accounts:login")


def verification_pending(request: HttpRequest) -> HttpResponse:
    """Show verification pending page after signup"""
    return render(request, "accounts/verification_pending.html")


@login_required
def wellness_test_view(request: HttpRequest) -> HttpResponse:
    """10-Question Mental Wellness Test"""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)

    # Check if already completed
    try:
        existing_test = UserWellnessTest.objects.get(user=request.user)
        if request.method != "POST":
            messages.info(request, "You've already completed the wellness test. You can update it here.")
    except UserWellnessTest.DoesNotExist:
        existing_test = None

    if request.method == "POST":
        try:
            # Get all answers
            data = {
                'q1_emotionally_balanced': int(request.POST.get('q1', 0)),
                'q2_anxious_overwhelmed': int(request.POST.get('q2', 0)),
                'q3_focus_ability': int(request.POST.get('q3', 0)),
                'q4_sleep_quality': int(request.POST.get('q4', 0)),
                'q5_self_confidence': int(request.POST.get('q5', 0)),
                'q6_social_support': int(request.POST.get('q6', 0)),
                'q7_motivation': int(request.POST.get('q7', 0)),
                'q8_loneliness': int(request.POST.get('q8', 0)),
                'q9_relaxation_time': int(request.POST.get('q9', 0)),
                'q10_life_meaning': int(request.POST.get('q10', 0)),
            }

            # Validate all answers are 1-5
            if all(1 <= v <= 5 for v in data.values()):
                if existing_test:
                    # Update existing
                    for key, value in data.items():
                        setattr(existing_test, key, value)
                    existing_test.save()
                else:
                    # Create new
                    UserWellnessTest.objects.create(user=request.user, **data)

                profile.wellness_test_completed = True
                profile.save(update_fields=["wellness_test_completed"])
                messages.success(request, "Wellness test completed! This helps us provide better support.")
                return redirect("dashboard:index")
            else:
                messages.error(request, "Please answer all questions with values between 1-5.")
        except (ValueError, KeyError) as e:
            messages.error(request, "Please answer all questions.")

    questions = [
        {"num": 1, "text": "Do you feel emotionally balanced most of the time?", "field": "q1"},
        {"num": 2, "text": "Do you often feel anxious, worried, or overwhelmed?", "field": "q2"},
        {"num": 3, "text": "Do you find it easy to focus on what you're doing?", "field": "q3"},
        {"num": 4, "text": "Do you sleep well and wake up feeling fresh?", "field": "q4"},
        {"num": 5, "text": "Do you feel confident in yourself and your abilities?", "field": "q5"},
        {"num": 6, "text": "Do you have supportive people to talk to when you're upset?", "field": "q6"},
        {"num": 7, "text": "Do you feel motivated to do your daily tasks or goals?", "field": "q7"},
        {"num": 8, "text": "Do you often feel lonely or disconnected from others?", "field": "q8"},
        {"num": 9, "text": "Do you take time to relax, meditate, or enjoy peaceful moments?", "field": "q9"},
        {"num": 10, "text": "Do you feel that your life has meaning or direction?", "field": "q10"},
    ]

    return render(request, "accounts/wellness_test.html", {
        "questions": questions,
        "existing_test": existing_test
    })
