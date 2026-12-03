"""Pruebas de clima y ficha del municipio con respuestas simuladas."""

from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase

from apps.core.models import ApiError
from apps.places.services import repository

DAYS = [f"2026-12-{day:02d}" for day in range(2, 9)]
PAYLOAD = {
    "current": {"temperature_2m": 22.5},
    "daily": {
        "time": DAYS,
        "temperature_2m_min": [16] * 7,
        "temperature_2m_max": [27] * 7,
        "precipitation_probability_max": [60] * 7,
    },
}
URL = "/api/v1/municipalities/medellin/weather/"
REQUEST = "apps.geodata.services.weather.http_client.request"
DOWN = ApiError("upstream_unavailable", "x", 502)


def response(payload=PAYLOAD):
    return mock.Mock(json=mock.Mock(return_value=payload))


class WeatherTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    @mock.patch(REQUEST, return_value=response())
    def test_weather_is_cached(self, send):
        first = self.client.get(URL).json()
        self.client.get(URL)
        self.assertEqual(send.call_count, 1)
        self.assertEqual((first["temp_c"], first["precip_prob"]), (22.5, 60))
        self.assertEqual(len(first["forecast_7d"]), 7)
        self.assertIn("CC BY 4.0", first["attribution"])

    def test_falls_back_to_last_value(self):
        with mock.patch(REQUEST, return_value=response()):
            self.client.get(URL)
        cache.delete("weather:medellin")
        with mock.patch(REQUEST, side_effect=DOWN):
            data = self.client.get(URL).json()
        self.assertEqual(data["data_status"], "snapshot")

    @mock.patch(REQUEST, side_effect=DOWN)
    def test_error_without_previous_value(self, _send):
        self.assertEqual(self.client.get(URL).status_code, 502)

    @mock.patch(REQUEST, return_value=response({"current": {}}))
    def test_malformed_answer(self, _send):
        self.assertEqual(self.client.get(URL).status_code, 502)

    def test_unknown_municipality(self):
        self.assertEqual(self.client.get("/api/v1/municipalities/quibdo/weather/").status_code, 404)


class DetailTests(SimpleTestCase):
    def test_detail_counts_places(self):
        places = [{"municipality_id": "medellin", "place_type": "lodging"}] * 2
        with (
            mock.patch.object(repository, "current_places", return_value=places),
            mock.patch.object(repository, "SNAPSHOT_PATH", mock.Mock(exists=lambda: True)),
        ):
            data = self.client.get("/api/v1/municipalities/medellin/").json()
        self.assertEqual(data["place_counts"]["lodging"], 2)
        self.assertEqual(data["place_counts"]["restaurant"], 0)
        self.assertNotIn("polygon", data)

    def test_detail_without_places_snapshot(self):
        with mock.patch.object(repository, "SNAPSHOT_PATH", mock.Mock(exists=lambda: False)):
            data = self.client.get("/api/v1/municipalities/medellin/").json()
        self.assertIsNone(data["place_counts"])
