from unittest import mock

from django.test import SimpleTestCase

from apps.reviews.models import Review
from apps.reviews.services import seed_reader

GOOD = {
    "id": "r1",
    "place_id": "osm:node/1",
    "rating": 4,
    "text": "Tranquilo.",
    "author_alias": "Equipo",
    "date": "2026-12-01",
    "source": "Reseña del equipo",
    "is_demo": False,
}


class SeedTests(SimpleTestCase):
    def test_seed_file_is_valid(self):
        for review in seed_reader.load_reviews():
            self.assertTrue(review.source)

    def test_rejects_review_without_source_or_with_bad_rating(self):
        for change in ({"source": " "}, {"rating": 6}, {"is_demo": "no"}, {"date": "ayer"}):
            with self.assertRaises(ValueError, msg=change):
                seed_reader.parse({**GOOD, **change})

    def test_demo_reviews_do_not_count_in_average(self):
        items = (Review(**GOOD), Review(**{**GOOD, "id": "r2", "rating": 1, "is_demo": True}))
        with mock.patch.object(seed_reader, "load_reviews", return_value=items):
            body = self.client.get("/api/v1/places/osm:node/1/reviews/").json()
        self.assertEqual((body["count"], body["average"]), (2, 4.0))

    def test_place_without_reviews(self):
        body = self.client.get("/api/v1/places/osm:node/999/reviews/").json()
        self.assertEqual(body, {"results": [], "count": 0, "average": None})
