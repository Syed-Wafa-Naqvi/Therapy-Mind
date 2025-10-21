from django.urls import path
from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("signup/", views.signup_view, name="signup"),
    path("profile/", views.profile_view, name="profile"),
    path("delete/", views.delete_account_view, name="delete_account"),
    path("verify/<uuid:token>/", views.verify_email, name="verify_email"),
    path("verification-pending/", views.verification_pending, name="verification_pending"),
    path("wellness-test/", views.wellness_test_view, name="wellness_test"),
]
