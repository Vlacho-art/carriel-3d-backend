"""Pruebas de vigencia, puntaje, limpieza, filtros y snapshot real."""

from datetime import date
from unittest import skipUnless

from django.test import SimpleTestCase

from apps.core.models import ApiError
from apps.geodata.services import boundaries
from apps.places.services import filters, freshness, overpass_pois, repository

TODAY = date(2026, 12, 2)


class Index:
    def find(self, lat, lon):
        return "medellin" if lat > 0 else None


def element(number, lat=6.2, timestamp="2026-01-01T00:00:00Z", **tags):
    tags = {"name": "La Casa", "tourism": "hotel", **tags}
    return {
        "type": "node",
        "id": number,
        "lat": lat,
        "lon": -75.5,
        "timestamp": timestamp,
        "tags": tags,
    }


class FreshnessTests(SimpleTestCase):
    def test_closed_markers(self):
        for tags in [
            {"disused:amenity": "cafe"},
            {"was:name": "x"},
            {"abandoned": "yes"},
            {"opening_hours": "closed"},
        ]:
            self.assertTrue(freshness.is_closed(tags), tags)
        self.assertFalse(freshness.is_closed({"opening_hours": "24/7"}))

    def test_24_month_limit(self):
        self.assertEqual(freshness.freshness(date(2024, 12, 3), TODAY), "current")
        self.assertEqual(freshness.freshness(date(2024, 12, 1), TODAY), "verify")
        self.assertEqual(freshness.freshness(None, TODAY), "verify")

    def test_check_date_wins_over_edit_date(self):
        found = freshness.last_check({"check_date": "2020-05-01"}, "2026-01-01T00:00:00Z", TODAY)
        self.assertEqual(found, date(2020, 5, 1))

    def test_approved_score(self):
        full = {"phone": "1", "opening_hours": "24/7", "addr:street": "x", "wikidata": "Q1"}
        self.assertEqual(freshness.score(full, date(2026, 1, 1), TODAY), 100)
        self.assertEqual(freshness.score({"website": "x"}, date(2000, 1, 1), TODAY), 25)


def pandas_loads():
    """Algunos equipos con Windows bloquean sus DLL (BUG-03); en CI siempre carga."""
    try:
        import pandas  # noqa: F401
    except ImportError:
        return False
    return True


@skipUnless(pandas_loads(), "pandas no carga en este equipo (BUG-03)")
class CleanTests(SimpleTestCase):
    def test_discards_invalid_closed_and_outside(self):
        elements = [
            element(1, name=" "),
            element(2, lat=-1),
            element(3, disused="yes"),
            element(4, tourism="information"),
            element(5),
        ]
        self.assertEqual(
            [p.id for p in overpass_pois.clean(elements, Index(), TODAY)], ["osm:node/5"]
        )

    def test_deduplicates_keeping_most_complete(self):
        found = overpass_pois.clean([element(1), element(2, phone="1")], Index(), TODAY)
        self.assertEqual([p.id for p in found], ["osm:node/2"])


def place(**values):
    base = {
        "id": "osm:node/1",
        "name": "Hostal Águila",
        "place_type": "lodging",
        "municipality_id": "guatape",
        "tags": ["nature"],
        "score": 55,
        "lat": 1,
        "lon": 2,
        "freshness": "current",
        "price_min": None,
        "price_max": None,
    }
    return {**base, **values}


def criteria(**params):
    return filters.parse(params, {"guatape"}, {"oriente"})


class FilterTests(SimpleTestCase):
    def apply(self, items, **params):
        return filters.apply(items, criteria(**params), {"guatape": "oriente"})

    def test_combined_filters_ignore_accents(self):
        self.assertEqual(
            len(
                self.apply(
                    [place()],
                    q="aguila",
                    type="lodging",
                    subregion="oriente",
                    interests="nature,culture",
                )
            ),
            1,
        )
        self.assertEqual(self.apply([place()], q="aguila", score_min="60"), [])

    def test_price_overlap_and_unknown_price(self):
        priced = place(price_min=100, price_max=200)
        self.assertEqual(len(self.apply([priced, place()], price_min="150")), 1)
        self.assertEqual(self.apply([priced], price_max="50"), [])

    def test_never_returns_closed(self):
        self.assertEqual(self.apply([place(freshness="closed")]), [])

    def test_invalid_parameters(self):
        for params in [
            {"type": "x"},
            {"page_size": "101"},
            {"page": "0"},
            {"score_min": "²"},
            {"interests": "x"},
            {"price_min": "9", "price_max": "1"},
            {"municipality": "quibdo"},
            {"q": "a" * 81},
        ]:
            with self.subTest(params=params), self.assertRaises(ApiError):
                criteria(**params)


class SnapshotTests(SimpleTestCase):
    def test_places_are_valid(self):
        municipalities = {m["id"] for m in boundaries.list_municipalities()}
        places = repository.load_snapshot()["places"]
        self.assertGreater(len(places), 1000)
        self.assertEqual(len({p["id"] for p in places}), len(places))
        for p in places:
            self.assertTrue(p["name"] and p["source"] and p["municipality_id"] in municipalities)
            self.assertNotEqual(p["freshness"], "closed")

    def test_list_map_view_and_detail(self):
        data = self.client.get(
            "/api/v1/places/?municipality=medellin&type=lodging&view=map&page_size=5"
        ).json()
        self.assertEqual(len(data["results"]), 5)
        self.assertGreater(data["count"], 5)
        self.assertEqual(set(data["results"][0]), set(filters.MAP_FIELDS))
        detail = self.client.get(f"/api/v1/places/{data['results'][0]['id']}/")
        self.assertEqual(detail.json()["municipality_id"], "medellin")

    def test_errors(self):
        self.assertEqual(self.client.get("/api/v1/places/?type=x").status_code, 400)
        self.assertEqual(self.client.get("/api/v1/places/osm:node/0/").status_code, 404)


class MapPaginationTests(SimpleTestCase):
    URL = "/api/v1/places/"

    def test_map_view_returns_every_marker_with_minimum_fields(self):
        params = {"municipality": "medellin", "view": "map", "page_size": 2000}
        data = self.client.get(self.URL, params).json()
        self.assertGreater(data["count"], 100)
        self.assertEqual(len(data["results"]), min(data["count"], 2000))
        self.assertNotIn("description", data["results"][0])

    def test_limits_by_view(self):
        for params in ({"page_size": 101}, {"view": "map", "page_size": 2001}):
            self.assertEqual(self.client.get(self.URL, params).status_code, 400, params)
