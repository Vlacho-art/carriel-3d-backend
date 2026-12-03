"""Refresco en vivo por municipio (RF-14) con los límites de uso justo de API-01.

Máximo 1 intento por municipio cada 24 h, 1 consulta simultánea y 100 al día. Los límites
viven en la memoria del proceso. Ante cualquier fallo se sirve el snapshot.
"""

import logging
import threading
from dataclasses import asdict
from functools import lru_cache

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from shapely.geometry import shape

from apps.core.cache import TTL_PLACES
from apps.core.models import ApiError
from apps.geodata.services import boundaries
from apps.places.services import overpass_pois

DAILY_LIMIT = 100
SERVER_TIMEOUT = 20  # por debajo del límite de 30 s de gunicorn
CLIENT_TIMEOUT = 25
LOCK = threading.Lock()
log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def municipality_index():
    return overpass_pois.MunicipalityIndex(boundaries.load_snapshot())


def bounding_box(municipality_id):
    feature = next(
        f
        for f in boundaries.load_snapshot()["features"]
        if f["properties"]["id"] == municipality_id
    )
    west, south, east, north = shape(feature["geometry"]).bounds
    return south, west, north, east


def take_quota(today):
    key = f"overpass:count:{today.isoformat()}"
    used = cache.get(key, 0)
    if used >= DAILY_LIMIT:
        return False
    cache.set(key, used + 1, TTL_PLACES)
    return True


def download(municipality_id, today):
    elements = overpass_pois.fetch(
        bounding_box(municipality_id), SERVER_TIMEOUT, timeout=CLIENT_TIMEOUT, retries=0
    )
    index, unique = municipality_index(), {}
    for element in elements:
        place = overpass_pois.to_place(element, index, today)
        if place is None or place.municipality_id != municipality_id:
            continue
        key = (place.name.casefold(), place.place_type, round(place.lat, 3), round(place.lon, 3))
        if key not in unique or place.score > unique[key].score:
            unique[key] = place
    return [asdict(place) for place in unique.values()]


def refresh(municipality_id):
    """Devuelve {"places", "as_of"} en vivo, o None para usar el snapshot."""
    if not settings.LIVE_REFRESH:
        return None
    key = f"places:live:{municipality_id}"
    found = cache.get(key)
    attempted = f"places:tried:{municipality_id}"
    if found is not None or cache.get(attempted) or not LOCK.acquire(blocking=False):
        return found
    try:
        today = timezone.localdate()
        if not take_quota(today):
            return None
        cache.set(attempted, True, TTL_PLACES)
        found = {"places": download(municipality_id, today), "as_of": today.isoformat()}
        cache.set(key, found, TTL_PLACES)
        return found
    except (ApiError, KeyError, ValueError) as error:
        log.warning("Refresco de %s fallido: %s", municipality_id, error)
        return None
    finally:
        LOCK.release()


def cached_place(place_id, municipality_ids):
    """Busca un lugar nuevo, que aún no está en el snapshot, entre los refrescados."""
    keys = [f"places:live:{item}" for item in municipality_ids]
    for found in cache.get_many(keys).values():
        for place in found["places"]:
            if place["id"] == place_id:
                return place
    return None
