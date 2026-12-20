from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.test import SimpleTestCase
from django.urls import reverse


class FaviconTests(SimpleTestCase):
    def test_root_favicon_redirects_to_existing_icon(self):
        icon = "images/favicon.ico"
        self.assertIsNotNone(finders.find(icon))
        self.assertRedirects(self.client.get(reverse("main:favicon")), static(icon),
                             fetch_redirect_response=False)
