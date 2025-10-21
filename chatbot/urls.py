from django.urls import path
from . import views

app_name = "chatbot"

urlpatterns = [
    path("", views.chat_page, name="chat_page"),
    path("send/", views.send_message, name="send_message"),
    path("end/", views.end_session, name="end_session"),
]
