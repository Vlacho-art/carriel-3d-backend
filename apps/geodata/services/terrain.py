"""Relieve: teselas Terrarium (API-04) remuestreadas a una rejilla regular en lat/lon."""

import base64
import io
import json
import math
from functools import lru_cache

import numpy as np
from django.conf import settings
from PIL import Image
from shapely.geometry import shape

from apps.core import http_client
from apps.core.models import ApiError

SNAPSHOT_PATH = settings.BASE_DIR / "data" / "processed" / "terrain.json"
TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
ZOOM = 9  # unos 300 m por píxel: suficiente para celdas de ~1,5 km
TILE_SIZE = 256
GRID_SIZE = 256
SUPERSAMPLE = 4  # muestras por lado en cada celda, para promediar en vez de saltar picos
BBOX_MARGIN = 0.05  # grados alrededor del departamento


def decode_terrarium(rgb):
    """(R*256 + G + B/256) - 32768, en metros."""
    rgb = rgb.astype(np.float64)
    return rgb[..., 0] * 256 + rgb[..., 1] + rgb[..., 2] / 256 - 32768


def department_bbox(collection):
    """[oeste, sur, este, norte] de los límites, con margen."""
    bounds = [
        shape(f["geometry"]).bounds
        for f in collection["features"]
        if f["properties"]["kind"] == "subregion"
    ]
    west, south = (min(b[i] for b in bounds) - BBOX_MARGIN for i in (0, 1))
    east, north = (max(b[i] for b in bounds) + BBOX_MARGIN for i in (2, 3))
    return [round(v, 5) for v in (west, south, east, north)]


def pixel_x(lon):
    return (lon + 180) / 360 * 2**ZOOM * TILE_SIZE


def pixel_y(lat):
    """Fila global en Web Mercator."""
    mercator = np.arcsinh(np.tan(np.radians(lat)))
    return (1 - mercator / math.pi) / 2 * 2**ZOOM * TILE_SIZE


def fetch_tile(x, y):
    content = http_client.request("GET", TILE_URL.format(z=ZOOM, x=x, y=y), timeout=60).content
    return np.asarray(Image.open(io.BytesIO(content)).convert("RGB"))


def build_grid(bbox, fetch=fetch_tile, size=GRID_SIZE):
    """Rejilla Int16 de size×size; la fila 0 es el norte y la columna 0 el oeste."""
    west, south, east, north = bbox
    first_x, last_x = (int(pixel_x(lon) // TILE_SIZE) for lon in (west, east))
    first_y, last_y = (int(pixel_y(lat) // TILE_SIZE) for lat in (north, south))
    mosaic = np.vstack(
        [
            np.hstack([decode_terrarium(fetch(x, y)) for x in range(first_x, last_x + 1)])
            for y in range(first_y, last_y + 1)
        ]
    )
    samples = size * SUPERSAMPLE
    offsets = (np.arange(samples) + 0.5) / samples
    columns = pixel_x(west + offsets * (east - west)) - first_x * TILE_SIZE
    rows = pixel_y(north - offsets * (north - south)) - first_y * TILE_SIZE
    sampled = mosaic[np.ix_(rows.astype(int), columns.astype(int))]
    grid = sampled.reshape(size, SUPERSAMPLE, size, SUPERSAMPLE).mean(axis=(1, 3))
    return np.rint(grid).astype("<i2")


def to_snapshot(grid, bbox, as_of):
    height, width = grid.shape
    return {
        "width": width,
        "height": height,
        "bbox": bbox,
        "min_m": int(grid.min()),
        "max_m": int(grid.max()),
        "encoding": "int16-le-base64",
        "row_order": "north_to_south",
        "elevations": base64.b64encode(grid.tobytes()).decode(),
        "source": "AWS Terrain Tiles (Terrarium)",
        "attribution": "Relieve: Terrain Tiles (Mapzen, AWS Open Data), con datos SRTM y otros",
        "as_of": as_of,
    }


def decode_grid(snapshot):
    raw = base64.b64decode(snapshot["elevations"])
    return np.frombuffer(raw, dtype="<i2").reshape(snapshot["height"], snapshot["width"])


def elevation_at(grid, bbox, lat, lon):
    """Altura de la celda que contiene el punto, o None si cae fuera."""
    west, south, east, north = bbox
    if not (west <= lon <= east and south <= lat <= north):
        return None
    height, width = grid.shape
    row = min(int((north - lat) / (north - south) * height), height - 1)
    column = min(int((lon - west) / (east - west) * width), width - 1)
    return int(grid[row, column])


@lru_cache(maxsize=1)
def load_snapshot():
    if not SNAPSHOT_PATH.exists():
        raise ApiError("data_unavailable", "El relieve todavía no está disponible.", 503)
    return json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_grid():
    return decode_grid(load_snapshot())
