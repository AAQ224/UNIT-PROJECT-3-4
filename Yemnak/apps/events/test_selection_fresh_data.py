from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.test import TestCase

from apps.bookings.tests import BookingTestMixin
from apps.services.models import Service

from .models import EventNeed, EventService
from .needs import ensure_event_needs
from .selection_services import (
    add_event_service,
    remove_event_service,
    update_event_service_quantity,
)






class SelectionFreshDataTests(BookingTestMixin, TestCase):
    def setUp(self):
        ensure_event_needs(self.event)
        EventNeed.objects.filter(event=self.event).update(status="needed")
    def get_selection(self):
        return EventService.objects.get(
            event=self.event, service=self.service
        )

    def test_remove_refused_when_booking_created_after_loading(self):
        selection = self.get_selection()
        self.submit()
        with self.assertRaises(ValidationError):
            remove_event_service(actor=self.customer, selection=selection)
        self.assertTrue(
            EventService.objects.filter(pk=selection.pk).exists()
        )

    def test_update_refused_when_booking_created_after_loading(self):
        selection = self.get_selection()
        self.submit()
        with self.assertRaises(ValidationError):
            update_event_service_quantity(
                actor=self.customer, selection=selection, quantity=2
            )

    def test_add_refused_when_service_stopped_after_loading(self):
        stale_service = Service.objects.get(pk=self.service.pk)
        EventService.objects.filter(event=self.event).delete()
        other_status = next(
            value
            for value, _ in Service.Status.choices
            if value != Service.Status.PUBLISHED
        )
        Service.objects.filter(pk=self.service.pk).update(
            status=other_status
        )
        with self.assertRaises(ValidationError):
            add_event_service(
                actor=self.customer,
                event=self.event,
                service=stale_service,
            )
        self.assertEqual(EventService.objects.count(), 0)

    def test_add_refused_when_booking_exists_for_stale_event(self):
        self.submit()
        EventService.objects.filter(event=self.event).delete()
        with self.assertRaises(ValidationError):
            add_event_service(
                actor=self.customer,
                event=self.event,
                service=self.service,
            )

    def test_remove_already_deleted_selection_is_404(self):
        selection = self.get_selection()
        EventService.objects.filter(pk=selection.pk).delete()
        with self.assertRaises(Http404):
            remove_event_service(actor=self.customer, selection=selection)

    def test_other_customer_cannot_remove_selection(self):
        selection = self.get_selection()
        with self.assertRaises(Http404):
            remove_event_service(
                actor=self.other_customer, selection=selection
            )
        self.assertTrue(
            EventService.objects.filter(pk=selection.pk).exists()
        )

    def test_provider_cannot_add_service(self):
        EventService.objects.filter(event=self.event).delete()
        with self.assertRaises(PermissionDenied):
            add_event_service(
                actor=self.provider_user,
                event=self.event,
                service=self.service,
            )