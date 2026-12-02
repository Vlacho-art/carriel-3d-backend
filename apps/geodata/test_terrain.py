"""Pruebas del relieve: decodificación, remuestreo y snapshot real."""

from unittest import mock

import numpy as np
import shapely
from django.test import SimpleTestCase
from shapely.geometry import shape
from shapely.ops import unary_union

from apps.geodata.services import boundaries, terrain


def flat_tile(meters):
    value = meters + 32768
    return np.full((256, 256, 3), (value // 256, value % 256, 0), dtype=np.uint8)


class DecodeTests(SimpleTestCase):
    def test_terrarium_formula(self):
        pixels = np.array([[128, 0, 0], [133, 220, 128], [127, 255, 0]], dtype=np.uint8)
        self.assertEqual(list(terrain.decode_terrarium(pixels)), [0, 1500.5, -1])

    def test_grid_shape_orientation_and_encoding(self):
        bbox = [-76.0, 5.5, -75.0, 7.5]
        north_row = int(terrain.pixel_y(7.5) // 256)
        grid = terrain.build_grid(
            bbox, fetch=lambda x, y: flat_tile(2000 if y == north_row else 500), size=8
        )
        self.assertEqual(grid.shape, (8, 8))
        self.assertEqual((grid[0, 0], grid[-1, 0]), (2000, 500))
        snapshot = terrain.to_snapshot(grid, bbox, "2026-01-01")
        np.testing.assert_array_equal(terrain.decode_grid(snapshot), grid)
        self.assertEqual(terrain.elevation_at(grid, bbox, 7.49, -75.99), 2000)
        self.assertIsNone(terrain.elevation_at(grid, bbox, 10, -75.5))


class SnapshotTests(SimpleTestCase):
    def test_size_and_plausible_range(self):
        snapshot = terrain.load_snapshot()
        self.assertEqual((snapshot["width"], snapshot["height"]), (256, 256))
        self.assertLessEqual(terrain.SNAPSHOT_PATH.stat().st_size, 300_000)
        self.assertTrue(3000 < snapshot["max_m"] < 4300, snapshot["max_m"])
        # El rectángulo incluye el fondo del Caribe (al noroeste): el mínimo global es negativo.
        self.assertTrue(-1000 < snapshot["min_m"] <= 0, snapshot["min_m"])

    def test_range_inside_antioquia(self):
        """En tierra solo hay ruido leve bajo cero (ciénagas del Atrato y costa)."""
        grid, (west, south, east, north) = terrain.load_grid(), terrain.load_snapshot()["bbox"]
        features = boundaries.load_snapshot()["features"]
        department = unary_union(
            [shape(f["geometry"]) for f in features if f["properties"]["kind"] == "subregion"]
        )
        rows, columns = np.indices(grid.shape)
        lats = north - (rows + 0.5) / grid.shape[0] * (north - south)
        lons = west + (columns + 0.5) / grid.shape[1] * (east - west)
        inside = grid[shapely.contains_xy(department, lons, lats)]
        self.assertTrue(-50 < inside.min() and inside.max() < 4300, (inside.min(), inside.max()))

    def test_known_places(self):
        """Alturas aproximadas conocidas; la celda promedia ~1,5 km."""
        grid, bbox = terrain.load_grid(), terrain.load_snapshot()["bbox"]
        places = {
            "Medellín, centro": (6.247, -75.566, 1500),
            "Rionegro": (6.155, -75.374, 2100),
            "Puerto Berrío": (6.49, -74.40, 125),
            "Santa Fe de Antioquia": (6.556, -75.828, 550),
        }
        for name, (lat, lon, expected) in places.items():
            with self.subTest(name):
                self.assertAlmostEqual(
                    terrain.elevation_at(grid, bbox, lat, lon), expected, delta=200
                )

    def test_endpoint_and_municipality_elevation(self):
        response = self.client.get("/api/v1/terrain/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data_status"], "snapshot")
        items = self.client.get("/api/v1/municipalities/").json()["results"]
        self.assertTrue(all(item["elevation_m"] is not None for item in items))

    def test_missing_terrain_does_not_break_list(self):
        missing = terrain.SNAPSHOT_PATH.with_name("no")
        terrain.load_snapshot.cache_clear()
        self.addCleanup(terrain.load_snapshot.cache_clear)
        with mock.patch.object(terrain, "SNAPSHOT_PATH", missing):
            self.assertEqual(self.client.get("/api/v1/terrain/").status_code, 503)
            items = self.client.get("/api/v1/municipalities/").json()["results"]
        self.assertIsNone(items[0]["elevation_m"])
