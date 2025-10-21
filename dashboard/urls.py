from django.urls import path
from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.index, name="index"),
    path("moodlog/add/", views.add_mood_log, name="add_mood_log"),
]