from __future__ import annotations
from decimal import Decimal, InvalidOperation
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from accounts.models import SubscriptionPlan, UserProfile
from django.utils import timezone
from .models import UserSubscription


@login_required
def plans(request: HttpRequest) -> HttpResponse:
    all_plans = SubscriptionPlan.objects.all().order_by("price")
    return render(request, "subscriptions/plans.html", {"plans": all_plans})


@login_required
def purchase(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        plan_id = request.POST.get("plan_id")
        amount_str = request.POST.get("amount", "0")
        try:
            amount = Decimal(amount_str)
        except (InvalidOperation, TypeError):
            return render(request, "subscriptions/purchase_result.html", {"ok": False, "msg": "Invalid amount."})
        try:
            plan = SubscriptionPlan.objects.get(id=plan_id)
        except SubscriptionPlan.DoesNotExist:
            return render(request, "subscriptions/purchase_result.html", {"ok": False, "msg": "Plan not found."})
        if amount != plan.price:
            return render(request, "subscriptions/purchase_result.html", {"ok": False, "msg": "Amount does not match the plan price."})
        UserSubscription.objects.filter(user=request.user, active=True).update(active=False)
        sub = UserSubscription.objects.create(user=request.user, plan=plan, active=True, sessions_remaining=plan.sessions_count)
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        profile.subscription = plan
        profile.prompts_left_today = plan.prompts_per_day
        profile.prompts_last_reset = timezone.now().date()
        profile.save(update_fields=["subscription", "prompts_left_today", "prompts_last_reset"])
        return render(request, "subscriptions/purchase_result.html", {"ok": True, "msg": "Plan activated."})
    return redirect("/subscriptions/")
