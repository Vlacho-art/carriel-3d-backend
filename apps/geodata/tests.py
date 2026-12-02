"""Pruebas de límites: armado con datos sintéticos y comprobación del snapshot real."""

import gzip
from unittest import mock

from django.test import SimpleTestCase

from apps.geodata.services import boundaries


def square(osm_id, level, name, x, y, size):
    ring = [(x, y), (x + size, y), (x + size, y + size), (x, y + size), (x, y)]
    way = {"type": "way", "role": "outer", "geometry": [{"lon": a, "lat": b} for a, b in ring]}
    return {"id": osm_id, "tags": {"admin_level": level, "name": name}, "members": [way]}


SEED = [{"id": "norte", "name": "Norte", "osm_relation": 1}]
RELATIONS = [
    square(1, "5", "Norte", 0, 0, 2),
    square(2, "6", "San José", 0, 0, 1),
    square(3, "6", "Vecino de otro departamento", 5, 5, 1),
]


class BuildTests(SimpleTestCase):
    def test_discards_municipalities_outside(self):
        collection = boundaries.build_collection(RELATIONS, SEED, "2026-01-01")
        props = [f["properties"] for f in collection["features"]]
        self.assertEqual([p["id"] for p in props], ["san-jose", "norte"])
        self.assertEqual(props[1]["municipality_ids"], ["san-jose"])

    def test_skips_excluded_relations(self):
        collection = boundaries.build_collection(RELATIONS, SEED, "2026-01-01", {2})
        self.assertEqual(collection["features"][-1]["properties"]["municipality_ids"], [])

    def test_validate_rejects_wrong_count(self):
        collection = boundaries.build_collection(RELATIONS, SEED, "2026-01-01")
        with self.assertRaises(ValueError):
            boundaries.validate(collection)


class SnapshotTests(SimpleTestCase):
    def test_125_municipalities_in_9_subregions(self):
        collection = boundaries.load_snapshot()
        boundaries.validate(collection)
        subregions = [
            f["properties"]
            for f in collection["features"]
            if f["properties"]["kind"] == "subregion"
        ]
        self.assertEqual(len(subregions), 9)
        self.assertEqual(sum(len(s["municipality_ids"]) for s in subregions), 125)

    def test_official_distribution(self):
        counts = {}
        for item in boundaries.list_municipalities():
            counts[item["subregion_id"]] = counts.get(item["subregion_id"], 0) + 1
        self.assertEqual(counts["occidente"], 19)
        self.assertEqual(counts["suroeste"], 23)
        self.assertEqual(counts["oriente"], 23)
        self.assertEqual(counts["norte"], 17)

    def test_response_size_and_content(self):
        response = self.client.get("/api/v1/boundaries/", headers={"accept-encoding": "gzip"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Encoding"], "gzip")
        self.assertLessEqual(len(response.content), 1_700_000)
        self.assertIn(b'"data_status"', gzip.decompress(response.content))

    def test_municipalities_list_and_filter(self):
        everything = self.client.get("/api/v1/municipalities/").json()
        valley = self.client.get("/api/v1/municipalities/?subregion=valle-de-aburra").json()
        self.assertEqual(everything["count"], 125)
        self.assertIn("medellin", [m["id"] for m in valley["results"]])
        self.assertNotIn("polygon", everything["results"][0])

    def test_unknown_subregion(self):
        response = self.client.get("/api/v1/municipalities/?subregion=choco")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "invalid_parameter")

    def test_missing_snapshot(self):
        boundaries.load_snapshot.cache_clear()
        self.addCleanup(boundaries.load_snapshot.cache_clear)
        with mock.patch.object(boundaries, "SNAPSHOT_PATH", boundaries.SEED_PATH.parent / "no"):
            response = self.client.get("/api/v1/boundaries/")
        self.assertEqual(response.status_code, 503)
