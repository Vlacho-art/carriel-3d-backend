"""Fotos libres de Wikimedia Commons enlazadas desde OpenStreetMap (PLAN D-35)."""

import json
from functools import lru_cache
from urllib.parse import unquote

from django.conf import settings

from apps.places.services import extras

PATH = settings.BASE_DIR / "data" / "processed" / "photos.json"


@lru_cache(maxsize=1)
def load():
    if not PATH.exists():
        return {}
    return json.loads(PATH.read_text(encoding="utf-8"))["photos"]


def of(place_id):
    """La foto libre del lugar o, para hoteles, la publicada en Google (PLAN D-45)."""
    free = load().get(place_id)
    if free:
        return free
    image = extras.load().get(place_id, {}).get("image")
    if not image:
        return None
    return {"url": image, "author": "Google", "license": None, "photo_url": None}


def attach(place, path_of):
    """Añade `photo` (o None) a un lugar, con la ruta propia de la imagen."""
    photo = of(place["id"])
    if photo:
        photo = {**photo, "url": path_of(photo["url"])}
    return {**place, "photo": photo}


def commons_file(tags):
    """Nombre del archivo en Commons según las etiquetas, o None."""
    direct = tags.get("wikimedia_commons", "")
    if direct.startswith("File:"):
        return direct[5:]
    url = tags.get("image", "").split("?")[0]
    if "/wiki/File:" in url:
        return unquote(url.split("/wiki/File:")[1])
    if url.startswith("https://upload.wikimedia.org/wikipedia/commons/") and "/thumb/" not in url:
        return unquote(url.rsplit("/", 1)[-1])
    return None
