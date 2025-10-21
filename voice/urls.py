from django.urls import path
from . import views

app_name = "voice"

urlpatterns = [
    path("stt/", views.speech_to_text, name="stt"),
    path("tts/", views.text_to_speech, name="tts"),
]
