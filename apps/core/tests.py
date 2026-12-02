"""Pruebas de infraestructura y contratos de API-01 a API-04.

Los contratos usan la red: solo corren con CONTRACT_TESTS=1.
"""

import io
import json
import os
from unittest import mock, skipUnless

import requests
from django.conf import settings
from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from PIL import Image

from apps.core import cache as core_cache
from apps.core import http_client
from apps.core.models import ApiError

SAMPLES_PATH = settings.BASE_DIR / "data" / "seed" / "api_samples.json"


class CoreViewTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_health(self):
        response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_status_page(self):
        self.assertContains(self.client.get("/"), "en funcionamiento")

    def test_unknown_api_route_uses_error_format(self):
        response = self.client.get("/api/v1/nada/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "not_found")

    @override_settings(THROTTLE_REQUESTS_PER_MINUTE=1)
    def test_throttle(self):
        with mock.patch("apps.core.middleware.time.time", return_value=1000):
            self.client.get("/api/v1/health/")
            response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, 429)

    def test_cors_only_allows_configured_origin(self):
        allowed = self.client.get("/api/v1/health/", headers={"origin": "http://localhost:3000"})
        other = self.client.get("/api/v1/health/", headers={"origin": "https://otro.example"})
        self.assertIn("Access-Control-Allow-Origin", allowed)
        self.assertNotIn("Access-Control-Allow-Origin", other)

    def test_unhandled_error_is_hidden(self):
        with mock.patch("apps.core.views.health_payload", side_effect=RuntimeError("x")):
            with self.assertLogs("apps.core.middleware", "ERROR"):
                response = self.client.get("/api/v1/health/")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["error"]["code"], "internal_error")


class HttpClientTests(SimpleTestCase):
    @mock.patch("apps.core.http_client.time.sleep")
    @mock.patch("apps.core.http_client.requests.request", side_effect=requests.Timeout)
    def test_retries_then_fails(self, send, _sleep):
        with self.assertRaises(ApiError):
            http_client.request("GET", "https://example.test")
        self.assertEqual(send.call_count, 3)

    @mock.patch("apps.core.http_client.requests.request")
    def test_client_error_is_not_retried(self, send):
        send.return_value = mock.Mock(ok=False, status_code=404)
        with self.assertRaises(ApiError):
            http_client.request("GET", "https://example.test")
        self.assertEqual(send.call_count, 1)

    def test_cache_calls_producer_once(self):
        cache.clear()
        producer = mock.Mock(return_value=7)
        for _ in range(2):
            self.assertEqual(core_cache.get_or_set("k", 60, producer), 7)
        producer.assert_called_once()


def save_sample(name, value):
    samples = json.loads(SAMPLES_PATH.read_text("utf-8")) if SAMPLES_PATH.exists() else {}
    samples[name] = value
    text = json.dumps(samples, ensure_ascii=False, indent=2, sort_keys=True)
    SAMPLES_PATH.write_text(text + "\n", encoding="utf-8")


@skipUnless(os.environ.get("CONTRACT_TESTS") == "1", "Requiere red: CONTRACT_TESTS=1")
@override_settings(HTTP_TIMEOUT_SECONDS=90)
class ApiContractTests(SimpleTestCase):
    def test_api01_overpass(self):
        query = (
            '[out:json][timeout:60];area["ISO3166-2"="CO-ANT"]->.a;'
            'rel(area.a)["boundary"="administrative"]["admin_level"="6"];out tags;'
        )
        data = http_client.request("POST", settings.OVERPASS_URL, data={"data": query}).json()
        elements = data["elements"]
        print(f"\nAPI-01: {len(elements)} relaciones admin_level=6")
        self.assertGreaterEqual(len(elements), 125)
        sample = {"total": len(elements), "elements": elements[:2], "license": "ODbL"}
        save_sample("overpass", sample)

    def test_api02_wikipedia(self):
        url = "https://es.wikipedia.org/api/rest_v1/page/summary/Medell%C3%ADn"
        data = http_client.request("GET", url).json()
        self.assertIn("Medellín", data["extract"])
        sample = {key: data[key] for key in ("title", "extract", "content_urls")}
        save_sample("wikipedia", {**sample, "license": "CC BY-SA"})

    def test_api03_open_meteo(self):
        params = {
            "latitude": 6.25,
            "longitude": -75.56,
            "current": "temperature_2m",
            "daily": "precipitation_probability_max,temperature_2m_max",
            "forecast_days": 7,
            "timezone": "America/Bogota",
        }
        url = "https://api.open-meteo.com/v1/forecast"
        data = http_client.request("GET", url, params=params).json()
        self.assertEqual(len(data["daily"]["time"]), 7)
        self.assertIn("temperature_2m", data["current"])
        save_sample("open_meteo", {**data, "license": "CC BY 4.0"})

    def test_api04_terrain_tiles(self):
        url = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/9/148/247.png"
        content = http_client.request("GET", url).content
        image = Image.open(io.BytesIO(content)).convert("RGB")
        red, green, blue = image.getpixel((128, 128))
        elevation = red * 256 + green + blue / 256 - 32768
        print(f"\nAPI-04: elevación central de la tesela {elevation:.0f} m")
        self.assertTrue(0 < elevation < 4500)
        save_sample("terrain_tiles", {"url": url, "size": image.size, "center_m": elevation})
