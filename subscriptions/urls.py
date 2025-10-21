from django.urls import path
from . import views

app_name = "subscriptions"

urlpatterns = [
    path("", views.plans, name="plans"),
    path("purchase/", views.purchase, name="purchase"),
]
