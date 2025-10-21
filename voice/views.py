from __future__ import annotations
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, JsonResponse


@login_required
def speech_to_text(request: HttpRequest) -> JsonResponse:
    # Placeholder endpoint that would accept audio and return dummy text
    return JsonResponse({"text": "[transcribed text placeholder]"})


@login_required
def text_to_speech(request: HttpRequest) -> JsonResponse:
    # Placeholder endpoint that would accept text and return dummy audio URL
    return JsonResponse({"audio_url": "/media/tts/placeholder.mp3"})
