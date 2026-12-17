
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.bookings.models import Booking
from apps.bookings.services import cancel_booking
from apps.bookings.tests import BookingTestMixin

from .event_services import (
    delete_event,
    save_event_update,
)
from .forms import EventForm
from .journey_forms import JourneyLocationForm
from .models import Event


User = get_user_model()


class EventWriteGuardTests(
    BookingTestMixin,
    TestCase,
):

    # ==========================================
    # HELPERS
    # ==========================================

    def fresh_event(self):

        return Event.objects.get(
            pk=self.event.pk
        )

    def event_data(self, **overrides):

        event = self.fresh_event()

        data = {
            "title": event.title,
            "event_type": event.event_type,
            "date": event.date.isoformat(),
            "location": event.location,
            "guests_count": event.guests_count,
            "budget": (
                str(event.budget)
                if event.budget is not None
                else ""
            ),
            "notes": event.notes,
        }

        data.update(overrides)

        return data

    def valid_form(self, **overrides):

        form = EventForm(
            self.event_data(**overrides),
            instance=self.fresh_event(),
        )

        self.assertTrue(
            form.is_valid(),
            form.errors,
        )

        return form

    def later_date(self):

        return (
            timezone.localdate()
            + timedelta(days=60)
        )

    # ==========================================
    # NORMAL UPDATE
    # ==========================================

    def test_can_update_event_without_bookings(self):

        form = self.valid_form(
            title="عنوان محدث",
            guests_count=80,
        )

        updated = save_event_update(
            actor=self.customer,
            form=form,
        )

        updated.refresh_from_db()

        self.assertEqual(
            updated.title,
            "عنوان محدث",
        )

        self.assertEqual(
            updated.guests_count,
            80,
        )

    # ==========================================
    # BOOKING CREATED AFTER VALIDATION
    # ==========================================

    def test_booking_created_after_validation_blocks_date_change(self):

        original_date = self.event.date

        form = self.valid_form(
            date=self.later_date().isoformat()
        )

        self.submit()

        with self.assertRaises(ValidationError):

            save_event_update(
                actor=self.customer,
                form=form,
            )

        self.assertEqual(
            self.fresh_event().date,
            original_date,
        )

        self.assertEqual(
            Booking.objects.filter(
                event=self.event,
                status=Booking.Status.PENDING,
            ).count(),
            1,
        )

    def test_booking_created_after_validation_blocks_guests_change(self):

        original_guests = (
            self.event.guests_count
        )

        form = self.valid_form(
            guests_count=100
        )

        self.submit()

        with self.assertRaises(ValidationError):

            save_event_update(
                actor=self.customer,
                form=form,
            )

        self.assertEqual(
            self.fresh_event().guests_count,
            original_guests,
        )

    def test_booking_created_after_validation_blocks_location_change(self):

        original_location = self.event.location

        form = JourneyLocationForm(
            {
                "venue_choice": "private",
                "location": "موقع مختلف",
            },
            instance=self.fresh_event(),
        )

        self.assertTrue(
            form.is_valid(),
            form.errors,
        )

        self.submit()

        with self.assertRaises(ValidationError):

            save_event_update(
                actor=self.customer,
                form=form,
            )

        self.assertEqual(
            self.fresh_event().location,
            original_location,
        )

    # ==========================================
    # NON-PROTECTED FIELDS
    # ==========================================

    def test_open_booking_allows_title_and_budget_update(self):

        self.submit()

        form = self.valid_form(
            title="عنوان جديد",
            budget="9000.00",
            notes="ملاحظات جديدة",
        )

        save_event_update(
            actor=self.customer,
            form=form,
        )

        event = self.fresh_event()

        self.assertEqual(
            event.title,
            "عنوان جديد",
        )

        self.assertEqual(
            event.budget,
            Decimal("9000.00"),
        )

        self.assertEqual(
            event.notes,
            "ملاحظات جديدة",
        )

    # ==========================================
    # STALE WRITE PROTECTION
    # ==========================================

    def test_unmodified_fields_are_not_overwritten(self):

        form = self.valid_form(
            title="عنوان جديد"
        )

        Event.objects.filter(
            pk=self.event.pk
        ).update(
            budget=Decimal("7000.00")
        )

        save_event_update(
            actor=self.customer,
            form=form,
        )

        event = self.fresh_event()

        self.assertEqual(
            event.title,
            "عنوان جديد",
        )

        self.assertEqual(
            event.budget,
            Decimal("7000.00"),
        )

    def test_conflicting_change_is_rejected(self):

        form = self.valid_form(
            title="العنوان الأول"
        )

        Event.objects.filter(
            pk=self.event.pk
        ).update(
            title="العنوان الثاني"
        )

        with self.assertRaises(ValidationError):

            save_event_update(
                actor=self.customer,
                form=form,
            )

        self.assertEqual(
            self.fresh_event().title,
            "العنوان الثاني",
        )

    def test_concurrent_venue_change_is_rejected(self):

        form = JourneyLocationForm(
            {
                "venue_choice": "private",
                "location": "موقع جديد",
            },
            instance=self.fresh_event(),
        )

        self.assertTrue(
            form.is_valid(),
            form.errors,
        )

        Event.objects.filter(
            pk=self.event.pk
        ).update(
            venue_choice="platform",
            location="",
        )

        with self.assertRaises(ValidationError):

            save_event_update(
                actor=self.customer,
                form=form,
            )

        event = self.fresh_event()

        self.assertEqual(
            event.venue_choice,
            "platform",
        )

        self.assertEqual(
            event.location,
            "",
        )

    # ==========================================
    # PERMISSIONS
    # ==========================================

    def test_stale_inactive_customer_cannot_update(self):

        original_title = self.event.title

        form = self.valid_form(
            title="عنوان غير مصرح به"
        )

        User.objects.filter(
            pk=self.customer.pk
        ).update(
            is_active=False
        )

        # Do not refresh the original actor.
        # The service must detect the account change.

        with self.assertRaises(PermissionDenied):

            save_event_update(
                actor=self.customer,
                form=form,
            )

        self.assertEqual(
            self.fresh_event().title,
            original_title,
        )

    def test_other_customer_cannot_update_event(self):

        form = self.valid_form(
            title="عنوان غير مصرح به"
        )

        with self.assertRaises(Http404):

            save_event_update(
                actor=self.other_customer,
                form=form,
            )

    # ==========================================
    # ATOMICITY
    # ==========================================

    def test_needs_failure_rolls_back_event_update(self):

        original_title = self.event.title

        form = self.valid_form(
            title="عنوان جديد"
        )

        with patch(
            "apps.events.event_services.ensure_event_needs",
            side_effect=RuntimeError(
                "فشل تحديث الاحتياجات"
            ),
        ):

            with self.assertRaises(RuntimeError):

                save_event_update(
                    actor=self.customer,
                    form=form,
                )

        self.assertEqual(
            self.fresh_event().title,
            original_title,
        )

    # ==========================================
    # DELETE GUARD
    # ==========================================

    def test_cannot_delete_event_with_pending_booking(self):

        self.submit()

        with self.assertRaises(ValidationError):

            delete_event(
                actor=self.customer,
                event_id=self.event.pk,
            )

        self.assertTrue(
            Event.objects.filter(
                pk=self.event.pk
            ).exists()
        )

    def test_cancelled_booking_still_prevents_event_deletion(self):

        booking = self.submit()[0]

        cancel_booking(
            actor=self.customer,
            booking_id=booking.pk,
            reason="إلغاء تجريبي",
        )

        with self.assertRaises(ValidationError):

            delete_event(
                actor=self.customer,
                event_id=self.event.pk,
            )

        self.assertTrue(
            Event.objects.filter(
                pk=self.event.pk
            ).exists()
        )

    def test_can_delete_event_without_bookings(self):

        event_id = self.event.pk

        delete_event(
            actor=self.customer,
            event_id=event_id,
        )

        self.assertFalse(
            Event.objects.filter(
                pk=event_id
            ).exists()
        )

    def test_other_customer_cannot_delete_event(self):

        with self.assertRaises(Http404):

            delete_event(
                actor=self.other_customer,
                event_id=self.event.pk,
            )

        self.assertTrue(
            Event.objects.filter(
                pk=self.event.pk
            ).exists()
        )

    # ==========================================
    # HTTP INTEGRATION
    # ==========================================

    def test_event_update_view_uses_safe_save_service(self):

        self.client.force_login(
            self.customer
        )

        with patch(
            "apps.events.views.save_event_update",
            wraps=save_event_update,
        ) as mocked_save:

            response = self.client.post(
                reverse(
                    "events:event_update",
                    args=[self.event.pk],
                ),
                self.event_data(
                    title="تعديل من الواجهة"
                ),
            )

        self.assertRedirects(
            response,
            reverse("events:event_list"),
        )

        mocked_save.assert_called_once()

        self.assertEqual(
            self.fresh_event().title,
            "تعديل من الواجهة",
        )

    def test_location_view_uses_safe_save_service(self):

        self.client.force_login(
            self.customer
        )

        with patch(
            "apps.events.views.save_event_update",
            wraps=save_event_update,
        ) as mocked_save:

            response = self.client.post(
                reverse(
                    "events:journey_location",
                    args=[self.event.pk],
                ),
                {
                    "venue_choice": "private",
                    "location": "موقع جديد",
                },
            )

        self.assertRedirects(
            response,
            reverse(
                "events:journey_needs",
                args=[self.event.pk],
            ),
        )

        mocked_save.assert_called_once()

        self.assertEqual(
            self.fresh_event().location,
            "موقع جديد",
        )
