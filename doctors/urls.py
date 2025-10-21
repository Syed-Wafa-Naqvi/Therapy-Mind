from django.urls import path
from . import views

app_name = "doctors"

urlpatterns = [
    path("", views.list_doctors, name="list_doctors"),
    path("<int:doctor_id>/", views.doctor_detail, name="doctor_detail"),
    path("book/", views.book_doctor, name="book_doctor"),
]
