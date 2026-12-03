"""Selección destacada: los lugares más reseñados de cada subregión (RF-17)."""

import json
import math
from difflib import SequenceMatcher
from functools import lru_cache

from django.conf import settings

from apps.geodata.services import boundaries
from apps.places.services import extras, photos

PATH = settings.BASE_DIR / "data" / "processed" / "featured.json"
PER_TYPE = 5
RATINGS_PATH = settings.BASE_DIR / "data" / "processed" / "ratings.json"
MIN_REVIEWS = 10
# Pueblo turístico principal de cada subregión: buscar por subregión devuelve todo Antioquia.
ANCHORS = {
    "bajo-cauca": "Caucasia",
    "magdalena-medio": "Doradal, Puerto Triunfo",
    "nordeste": "Segovia",
    "norte": "Santa Rosa de Osos",
    "occidente": "Santa Fe de Antioquia",
    "oriente": "Guatapé",
    "suroeste": "Jardín",
    "uraba": "Necoclí",
    "valle-de-aburra": "Medellín",
}


def distance_m(a, b):
    x = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    y = math.radians(b[0] - a[0])
    return 6_371_000 * math.hypot(x, y)


def similar(left, right):
    return SequenceMatcher(None, left.casefold(), right.casefold()).ratio() >= 0.6


def key_of(place):
    """Id del lugar del catálogo o, si el destacado no está en él, uno propio."""
    return place["place_id"] or f"destacado:{place['municipality_id']}:{place['name']}"


def match(name, point, place_type, places):
    """Id del lugar del catálogo con nombre parecido a menos de 300 m, o None."""
    best, found = 0.6, None
    for place in places:
        if place["place_type"] != place_type:
            continue
        if distance_m(point, (place["lat"], place["lon"])) > 300:
            continue
        ratio = SequenceMatcher(None, name.casefold(), place["name"].casefold()).ratio()
        if ratio >= best:
            best, found = ratio, place["id"]
    return found


# Solo hechos (nombre, ubicación, calificación, precio): los textos, fotos y enlaces
# de los resultados son de terceros y no se publican (PLAN D-34).
def lodging(item):
    price = (item.get("rate_per_night") or {}).get("extracted_lowest")
    return {
        "name": item.get("name"),
        "point": item.get("gps_coordinates"),
        "kind": item.get("type"),
        "rating": item.get("overall_rating"),
        "reviews": item.get("reviews"),
        "price_cop": price,
    }


def attraction(item):
    return {
        "name": item.get("title"),
        "point": item.get("gps_coordinates"),
        "kind": item.get("type"),
        "rating": item.get("rating"),
        "reviews": item.get("reviews"),
        "price_cop": None,
    }


def excluded(item, place_type):
    text = f"{item['name']} {item['kind']}".casefold()
    if "motel" in text:
        return True
    if place_type == "lodging":
        return item["kind"] == "vacation rental"
    # La búsqueda de atractivos también devuelve negocios de otro rubro.
    return any(word in text for word in ("hotel", "hostal", "restaurant", "agencia", "tour"))


def select(items, place_type, subregion_id, index, subregions, places):
    """Descarta lo ajeno a la subregión y ordena por número de reseñas."""
    chosen, seen = [], set()
    for item in sorted(items, key=lambda i: -(i["reviews"] or 0)):
        point = item.pop("point")
        if not item["name"] or not point or (item["reviews"] or 0) < MIN_REVIEWS:
            continue
        lat, lon = point["latitude"], point["longitude"]
        municipality = index.find(lat, lon)
        if subregions.get(municipality) != subregion_id or excluded(item, place_type):
            continue
        if item["name"].casefold() in seen:
            continue
        seen.add(item["name"].casefold())
        chosen.append(
            {
                **item,
                "place_type": place_type,
                "subregion_id": subregion_id,
                "municipality_id": municipality,
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "place_id": match(item["name"], (lat, lon), place_type, places),
            }
        )
        if len(chosen) == PER_TYPE:
            break
    return chosen


@lru_cache(maxsize=1)
def load():
    if not PATH.exists():
        return {"as_of": None, "places": []}
    return json.loads(PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def ratings():
    """Id del catálogo -> calificación y precio de referencia (destacados y SearchApi)."""
    data = load()
    found = {
        p["place_id"]: {
            "rating": p["rating"],
            "reviews": p["reviews"],
            "price_cop": p["price_cop"],
            "check_in": data.get("check_in"),
            "as_of": data["as_of"],
            "source": "Google (vía SerpApi)",
        }
        for p in data["places"]
        if p["place_id"] and p["rating"]
    }
    if RATINGS_PATH.exists():
        found.update(json.loads(RATINGS_PATH.read_text(encoding="utf-8"))["ratings"])
    for place_id, entry in extras.load().items():
        if entry.get("rating"):
            found.setdefault(place_id, entry["rating"])
    return found


def attach_rating(place):
    return {**place, "public_rating": ratings().get(place["id"])}


def credit(photo):
    return {k: v for k, v in photo.items() if k != "url"} if photo else None


def by_subregion(subregion_id, path_of):
    """La foto, si existe, es la libre del lugar del catálogo."""
    data = load()
    names = {m["id"]: m["name"] for m in boundaries.list_municipalities()}
    results = [
        {
            **p,
            "municipality_name": names.get(p["municipality_id"]),
            "image": path_of((photos.of(p["place_id"]) or {}).get("url")),
            "photo": credit(photos.of(p["place_id"])),
            "comments": extras.reviews_for(key_of(p)),
        }
        for p in data["places"]
        if p["subregion_id"] == subregion_id
    ]
    return {**{k: v for k, v in data.items() if k != "places"}, "results": results}
