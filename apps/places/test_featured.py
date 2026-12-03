import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.places.services import (
    extras,
    featured,
    media,
    photos,
    repository,
    searchapi,
    serpapi,
)
from apps.recommender.ml.content_based import similarity_reason

KEY = "a" * 64


class FeaturedTests(SimpleTestCase):
    def test_endpoint_gives_at_most_five_per_type_and_no_motels(self):
        body = self.client.get("/api/v1/featured/", {"subregion": "suroeste"}).json()
        kinds = [p["place_type"] for p in body["results"]]
        self.assertTrue(body["as_of"] and body["source"])
        for kind in ("lodging", "attraction"):
            self.assertTrue(1 <= kinds.count(kind) <= featured.PER_TYPE)
        self.assertFalse([p for p in body["results"] if "motel" in p["name"].casefold()])
        self.assertEqual(self.client.get("/api/v1/featured/").status_code, 400)

    def test_catalog_has_no_motels(self):
        self.assertFalse([p for p in repository.current_places() if p["category"] == "Motel"])

    def test_cache_avoids_second_request_and_never_stores_key(self):
        with (
            TemporaryDirectory() as folder,
            patch.object(serpapi, "CACHE_DIR", Path(folder)),
            patch.object(serpapi, "api_key", return_value=KEY),
            patch.object(serpapi.requests, "get") as get,
        ):
            get.return_value.status_code = 200
            get.return_value.json.return_value = {"link": f"https://x/?api_key={KEY}"}
            client = serpapi.Client(limit=1)
            for _ in range(2):
                client.search({"engine": "google_maps", "q": "a"})
            self.assertEqual((get.call_count, client.used), (1, 1))
            stored = next(Path(folder).iterdir()).read_text(encoding="utf-8")
            self.assertNotIn(KEY, stored)
            with self.assertRaises(RuntimeError):
                client.search({"engine": "google_maps", "q": "b"})

    def test_committed_data_has_no_key(self):
        self.assertNotIn("api_key", json.dumps(featured.load()))

    def test_committed_data_keeps_only_facts(self):
        for place in featured.load()["places"]:
            self.assertFalse({"description", "image", "url"} & set(place))

    def test_places_carry_public_rating_only_when_known(self):
        place_id, rating = next(iter(featured.ratings().items()))
        body = self.client.get(f"/api/v1/places/{place_id}/").json()
        self.assertEqual(body["public_rating"], rating)
        other = next(
            p["id"] for p in repository.current_places() if p["id"] not in featured.ratings()
        )
        self.assertIsNone(self.client.get(f"/api/v1/places/{other}/").json()["public_rating"])

    def test_commons_file_from_tags(self):
        self.assertEqual(photos.commons_file({"wikimedia_commons": "File:A.jpg"}), "A.jpg")
        self.assertIsNone(photos.commons_file({"image": "https://example.com/a.jpg"}))

    def test_reason_describes_place_and_distance(self):
        base = {
            "name": "Chorro",
            "category": "Cascada",
            "tags": ["nature"],
            "lat": 5.6,
            "lon": -75.8,
        }
        other = {**base, "name": "Otra", "municipality_id": "jardin", "lat": 5.63}
        self.assertEqual(
            similarity_reason(base, other, {"jardin": "Jardín"}),
            "Otra opción de cascada para quien busca naturaleza. "
            "Está en Jardín, a unos 3 km en línea recta de Chorro.",
        )

    def test_photos_go_through_our_api_and_only_known_ones(self):
        image = media.path_of(next(iter(photos.load().values()))["url"])
        self.assertTrue(image.startswith("photos/"))
        media.fetch.cache_clear()
        with patch.object(media.http_client, "request") as request:
            request.return_value.headers = {"Content-Type": "image/jpeg"}
            request.return_value.content = b"jpg"
            response = self.client.get(f"/api/v1/{image}")
            self.assertEqual((response.status_code, response.content), (200, b"jpg"))
            self.assertEqual(self.client.get("/api/v1/photos/0000/").status_code, 404)
            self.assertEqual(request.call_count, 1)
        media.fetch.cache_clear()

    def test_searchapi_caches_and_keeps_key_out_of_url_and_disk(self):
        with (
            TemporaryDirectory() as folder,
            patch.object(searchapi, "CACHE_DIR", Path(folder)),
            patch.object(searchapi, "api_key", return_value=KEY),
            patch.object(searchapi.requests, "get") as get,
        ):
            get.return_value.status_code = 200
            get.return_value.json.return_value = {"properties": []}
            client = searchapi.Client(limit=1)
            for _ in range(2):
                client.search({"engine": "google_hotels", "q": "a"})
            self.assertEqual(get.call_count, 1)
            self.assertNotIn(KEY, json.dumps(get.call_args.kwargs["params"]))
            self.assertNotIn(KEY, next(Path(folder).iterdir()).read_text(encoding="utf-8"))

    def test_ratings_file_keeps_only_facts(self):
        allowed = {"rating", "reviews", "price_cop", "check_in", "as_of", "source"}
        for rating in featured.ratings().values():
            self.assertEqual(set(rating), allowed)

    def test_review_fragments_are_short_positive_and_anonymous(self):
        raw = [
            {"rating": 1, "text": "x" * 80, "iso_date": "2026-01-01T00:00:00Z"},
            {"rating": 5, "text": "Escríbanme a a@b.com, excelente todo", "iso_date": "2026-01-01"},
            {
                "rating": 5,
                "text": "Muy limpio. " * 40,
                "iso_date": "2026-01-02T00:00:00Z",
                "user": {"name": "Persona"},
            },
        ]
        (kept,) = extras.fragments(raw)
        self.assertEqual(set(kept), {"author", "rating", "text", "date"})
        self.assertEqual(kept["author"], "Persona")
        self.assertEqual(extras.short_name("María Pérez Gómez"), "María P.")
        self.assertLessEqual(len(kept["text"]), extras.MAX_CHARS + 1)

    def test_reviews_endpoint_and_lodging_order(self):
        place_id = next(k for k, v in extras.load().items() if v["reviews"])
        body = self.client.get(f"/api/v1/places/{place_id}/reviews/").json()
        self.assertTrue(body["results"])
        for review in body["results"]:
            self.assertTrue(review["author_alias"])
            self.assertGreaterEqual(review["rating"], 4)
        listed = self.client.get("/api/v1/places/?municipality=jardin&type=lodging").json()
        self.assertTrue(extras.load()[listed["results"][0]["id"]]["reviews"])

    def test_budget_adds_chosen_lodging(self):
        found = self.client.get("/api/v1/budget/lodging-options/?municipality=jardin").json()
        option = found["results"][0]
        url = "/api/v1/budget/estimate/?municipality=jardin&days=3&people=3"
        without = self.client.get(url).json()
        chosen = self.client.get(
            url, {"municipality": "jardin", "days": 3, "people": 3, "lodging": option["id"]}
        ).json()
        extra = option["price_cop"] * 2 * 2  # 2 noches, 2 habitaciones
        self.assertIn("lodging", without["excluded"])
        self.assertNotIn("lodging", chosen["excluded"])
        self.assertEqual(chosen["total_mid"], without["total_mid"] + extra)
        self.assertEqual(self.client.get(url + "&lodging=osm:node/1").status_code, 400)

    def test_sights_with_comments_come_first(self):
        listed = self.client.get("/api/v1/places/?municipality=jardin&type=attraction").json()
        self.assertTrue(extras.reviews_for(listed["results"][0]["id"]))

    def test_featured_includes_comments(self):
        body = self.client.get("/api/v1/featured/?subregion=suroeste").json()
        self.assertTrue(any(place["comments"] for place in body["results"]))
