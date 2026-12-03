"""CP-14: refresco en vivo y respaldo con Overpass simulado."""

from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings

from apps.core.models import ApiError
from apps.geodata.services import boundaries
from apps.places.services import live_refresh, repository

REQUEST = "apps.places.services.overpass_pois.http_client.request"
URL = "/api/v1/places/?municipality=guatape"


def answer():
    point = next(m for m in boundaries.list_municipalities() if m["id"] == "guatape")["centroid"]
    element = {
        "type": "node",
        "id": 999999999999,
        "lat": point["lat"],
        "lon": point["lon"],
        "tags": {"name": "Mirador de prueba", "tourism": "viewpoint"},
    }
    return mock.Mock(json=mock.Mock(return_value={"elements": [element, element]}))


@override_settings(LIVE_REFRESH=True)
class LiveRefreshTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @mock.patch(REQUEST, side_effect=ApiError("upstream_unavailable", "x", 502))
    def test_overpass_down_serves_snapshot_with_date(self, send):
        data = self.client.get(URL).json()
        self.assertEqual(data["data_status"], "snapshot")
        self.assertEqual(data["as_of"], repository.load_snapshot()["as_of"])
        self.assertGreater(data["count"], 0)
        self.client.get(URL)
        self.assertEqual(send.call_count, 1)  # no insiste antes de 24 h
        self.assertEqual(send.call_args.kwargs["retries"], 0)

    def test_live_result_is_cached_and_deduplicated(self):
        with mock.patch(REQUEST, return_value=answer()) as send:
            data = self.client.get(URL).json()
            self.client.get(URL)
        self.assertEqual(send.call_count, 1)
        self.assertEqual((data["data_status"], data["count"]), ("live", 1))
        detail = self.client.get("/api/v1/places/osm:node/999999999999/")
        self.assertEqual(detail.status_code, 200)

    @mock.patch(REQUEST)
    def test_daily_limit_and_single_query(self, send):
        with mock.patch.object(live_refresh, "DAILY_LIMIT", 0):
            self.assertIsNone(live_refresh.refresh("guatape"))
        with live_refresh.LOCK:
            self.assertIsNone(live_refresh.refresh("jardin"))
        send.assert_not_called()

    @mock.patch(REQUEST)
    def test_without_municipality_there_is_no_query(self, send):
        self.client.get("/api/v1/places/")
        send.assert_not_called()
