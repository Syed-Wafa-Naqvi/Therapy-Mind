from __future__ import annotations
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render, get_object_or_404
from .models import Doctor, Booking
from django.utils.timezone import make_aware, now
from django.core.mail import send_mail
from django.conf import settings
from django.contrib import messages


@login_required
def list_doctors(request: HttpRequest) -> HttpResponse:
    doctors = Doctor.objects.all().order_by("name")
    return render(request, "doctors/list.html", {"doctors": doctors})


@login_required
def doctor_detail(request: HttpRequest, doctor_id: int) -> HttpResponse:
    """Show doctor details with fee information"""
    doctor = get_object_or_404(Doctor, id=doctor_id)

    # Generate available time slots (next 7 days, 9 AM - 5 PM, hourly)
    available_slots = []
    for day_offset in range(1, 8):  # Next 7 days
        date = now().date() + timedelta(days=day_offset)
        for hour in range(9, 17):  # 9 AM to 5 PM
            slot_time = make_aware(datetime.combine(date, datetime.min.time().replace(hour=hour)))
            available_slots.append(slot_time)

    return render(request, "doctors/detail.html", {
        "doctor": doctor,
        "available_slots": available_slots[:20]  # Show first 20 slots
    })


@login_required
def book_doctor(request: HttpRequest) -> HttpResponse:
    if request.method == "POST":
        doctor_id = request.POST.get("doctor_id")
        call_type = request.POST.get("call_type")
        scheduled_time_str = request.POST.get("scheduled_time")

        try:
            doctor = Doctor.objects.get(id=doctor_id)
        except Doctor.DoesNotExist:
            messages.error(request, "Doctor not found.")
            return redirect("/doctors/")

        # Validate call type
        if call_type not in ["video", "audio"]:
            messages.error(request, "Invalid call type.")
            return redirect(f"/doctors/{doctor.id}/")

        # Get the appropriate fee
        amount = doctor.video_call_fee if call_type == "video" else doctor.audio_call_fee

        # Parse scheduled time
        try:
            dt = make_aware(datetime.fromisoformat(scheduled_time_str))
        except Exception:
            messages.error(request, "Invalid date/time.")
            return redirect(f"/doctors/{doctor.id}/")

        # Check if time is in the future
        if dt <= now():
            messages.error(request, "Please select a future date and time.")
            return redirect(f"/doctors/{doctor.id}/")

        # Generate Zoom link with doctor name
        doctor_name_slug = doctor.name.lower().replace(" ", "-")
        zoom_link = f"https://zoom.us/j/{doctor_name_slug}-{int(dt.timestamp())}-{call_type}"

        # Create booking
        booking = Booking.objects.create(
            user=request.user,
            doctor=doctor,
            call_type=call_type,
            scheduled_time=dt,
            price=amount,
            zoom_link=zoom_link
        )

        # Send confirmation email
        if request.user.email:
            try:
                email_subject = f"Appointment Confirmation with Dr. {doctor.name}"
                email_body = f"""
Dear {request.user.first_name or request.user.username},

Your appointment has been successfully scheduled!

Appointment Details:
- Doctor: Dr. {doctor.name}
- Speciality: {doctor.speciality}
- Date & Time: {dt.strftime("%A, %B %d, %Y at %I:%M %p")}
- Call Type: {call_type.title()} Call
- Fee: ${amount}

Zoom Meeting Link:
{zoom_link}

Please join the meeting at the scheduled time using the link above.

If you need to reschedule or cancel, please contact us.

Best regards,
TherapyMind Team
                """

                send_mail(
                    subject=email_subject,
                    message=email_body,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    recipient_list=[request.user.email],
                    fail_silently=False,
                )
                messages.success(request, f"Appointment confirmed! Check your email ({request.user.email}) for details.")
            except Exception as e:
                print(f"Email send failed: {e}")
                messages.warning(request, "Appointment confirmed but email notification failed.")
        else:
            messages.success(request, "Appointment confirmed!")

        return render(request, "doctors/book_result.html", {
            "ok": True,
            "booking": booking,
            "doctor": doctor
        })

    return redirect("/doctors/")
