"""RF-10: los 125 municipios tienen cultura y platos, con fuente y licencia."""

from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase

from apps.core.models import ApiError
from apps.geodata.services import boundaries

REQUEST = "apps.culture.services.wikipedia.http_client.request"
DOWN = ApiError("upstream_unavailable", "x", 502)


class CultureTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @mock.patch(REQUEST, side_effect=DOWN)
    def test_every_municipality_has_culture_and_dishes(self, _send):
        municipalities = boundaries.list_municipalities()
        self.assertEqual(len(municipalities), 125)
        for item in municipalities:
            url = f"/api/v1/municipalities/{item['id']}/culture/"
            data = self.client.get(url, REMOTE_ADDR=item["id"]).json()
            note = data["note"]
            self.assertTrue(note["extract"] and note["source_url"] and note["license"], item["id"])
            self.assertEqual(note["municipality_id"], item["id"])
            self.assertNotIn("own_article", note)
            self.assertTrue(data["dishes"], item["id"])
            self.assertTrue(all(d["source"] and d["license"] for d in data["dishes"]))

    def test_live_article_is_cached(self):
        payload = {
            "title": "Medellín",
            "extract": "Texto",
            "content_urls": {"desktop": {"page": "https://es.wikipedia.org/wiki/Medell%C3%ADn"}},
        }
        response = mock.Mock(json=mock.Mock(return_value=payload))
        with mock.patch(REQUEST, return_value=response) as send:
            first = self.client.get("/api/v1/municipalities/medellin/culture/").json()
            self.client.get("/api/v1/municipalities/medellin/culture/")
        self.assertEqual(send.call_count, 1)
        self.assertEqual((first["data_status"], first["note"]["extract"]), ("live", "Texto"))

    def test_unknown_municipality(self):
        response = self.client.get("/api/v1/municipalities/quibdo/culture/")
        self.assertEqual(response.status_code, 404)
