"""Sirve las fotos desde nuestro backend: el navegador no llama a terceros (P2, CA-11).

Solo se piden las URL que ya figuran en photos.json y google_extras.json.
"""

import hashlib
from functools import lru_cache

from apps.core import http_client
from apps.core.models import ApiError
from apps.places.services import extras, photos

MAX_BYTES = 1_500_000


def key_of(url):
    return hashlib.sha256(url.encode()).hexdigest()[:16]


def path_of(url):
    """Ruta relativa al API, o None si el lugar no tiene foto."""
    return f"photos/{key_of(url)}/" if url else None


def known_urls():
    urls = [p["url"] for p in photos.load().values()]
    urls += [p["image"] for p in extras.load().values() if p["image"]]
    return {key_of(url): url for url in urls}


@lru_cache(maxsize=64)  # memoria acotada en Render
def fetch(key):
    url = known_urls().get(key)
    if url is None:
        raise ApiError("not_found", "La foto no existe.", 404)
    response = http_client.request("GET", url, timeout=15, retries=0)
    kind = response.headers.get("Content-Type", "")
    if not kind.startswith("image/") or len(response.content) > MAX_BYTES:
        raise ApiError("upstream_unavailable", "La foto no está disponible.", 502)
    return response.content, kind
