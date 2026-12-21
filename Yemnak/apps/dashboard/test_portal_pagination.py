from django.core.paginator import Paginator
from django.template import Context, Template
from django.test import RequestFactory, SimpleTestCase
from apps.dashboard.templatetags.portal_pagination import portal_page_url


class PortalPaginationTests(SimpleTestCase):
    def test_preserves_filters_and_other_pages(self):
        request = RequestFactory().get("/?q=photo&status=pending&booking_page=2&review_page=3")
        url = portal_page_url({"request": request}, 4, "booking_page", "activity-bookings")
        self.assertEqual(url, "?q=photo&status=pending&review_page=3&booking_page=4#activity-bookings")

    def test_invalid_page_and_elided_number_render(self):
        page = Paginator(list(range(100)), 10).get_page("bad")
        output = Template('{% include "dashboard/components/pagination.html" %}').render(
            Context({"page_obj": page, "request": RequestFactory().get("/?status=pending")})
        )
        self.assertIn('aria-current="page"', output)
        self.assertIn('status=pending&amp;page=2', output)
        self.assertIn('عرض 1 إلى 10 من أصل 100', output)
