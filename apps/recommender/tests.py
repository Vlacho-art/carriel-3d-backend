"""CA-09 y RN-10 sobre el modelo versionado."""

from django.test import SimpleTestCase

from apps.places.services import repository
from apps.recommender.ml import content_based

URL = "/api/v1/recommendations/"


class RecommenderTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.places = {p["id"]: p for p in repository.current_places()}

    def test_ca09_nature(self):
        results = self.client.get(URL, {"interests": "nature"}).json()["results"]
        top = results[:5]
        self.assertEqual(len(top), 5)
        self.assertGreaterEqual(sum("nature" in self.places[r["place_id"]]["tags"] for r in top), 3)
        for item in top:
            self.assertIn("naturaleza", item["reason"])
            self.assertTrue(0 <= item["similarity"] <= 1)

    def test_fewer_than_three_candidates_gives_nothing(self):
        model = content_based.load_model()
        few = [p for p in self.places.values() if "nature" in p["tags"]][:2]
        self.assertEqual(content_based.by_interests(model, few, {"nature"}), [])

    def test_municipality_filter(self):
        params = {"interests": "gastronomy", "municipality": "medellin"}
        results = self.client.get(URL, params).json()["results"]
        self.assertTrue(results)
        self.assertTrue(
            all(self.places[r["place_id"]]["municipality_id"] == "medellin" for r in results)
        )

    def test_similar_places(self):
        base = next(p for p in self.places.values() if p["category"] == "Mirador")
        results = self.client.get(f"/api/v1/places/{base['id']}/similar/").json()["results"]
        self.assertGreaterEqual(len(results), 3)
        for item in results:
            self.assertNotEqual(item["place_id"], base["id"])
            self.assertEqual(self.places[item["place_id"]]["place_type"], "attraction")
            self.assertIn(base["name"], item["reason"])
            self.assertIn("Está en", item["reason"])

    def test_invalid_parameters(self):
        self.assertEqual(self.client.get(URL).status_code, 400)
        self.assertEqual(self.client.get(URL, {"interests": "playa"}).status_code, 400)
        self.assertEqual(self.client.get("/api/v1/places/osm:node/1/similar/").status_code, 404)
