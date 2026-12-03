"""Validación de parámetros y filtros combinables (RF-07)."""

import unicodedata

from apps.core.models import ApiError
from apps.places.models import INTERESTS, PLACE_TYPES

MAX_PAGE_SIZE = 100
MAX_MAP_PAGE_SIZE = 2000  # marcadores con campos mínimos (PLAN D-27)
MAP_FIELDS = ("id", "name", "place_type", "municipality_id", "lat", "lon", "freshness")


def normalize(text):
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return plain.casefold().strip()


def invalid(message):
    return ApiError("invalid_parameter", message, 400)


def integer(params, name, low, high, default=None):
    raw = params.get(name)
    if raw in (None, ""):
        return default
    if not (raw.isascii() and raw.isdigit() and len(raw) <= 10 and low <= int(raw) <= high):
        raise invalid(f"{name} debe ser un entero entre {low} y {high}.")
    return int(raw)


def choice(params, name, allowed, default=None):
    raw = params.get(name) or default
    if raw is not None and raw not in allowed:
        raise invalid(f"{name} no es un valor permitido.")
    return raw


def parse(params, municipality_ids, subregion_ids):
    interests = [i for i in params.get("interests", "").split(",") if i]
    if any(i not in INTERESTS for i in interests):
        raise invalid("interests contiene un valor no permitido.")
    query = params.get("q", "")
    if len(query) > 80:
        raise invalid("q admite máximo 80 caracteres.")
    view = choice(params, "view", ("map", "card"), "card")
    max_size = MAX_MAP_PAGE_SIZE if view == "map" else MAX_PAGE_SIZE
    found = {
        "municipality": choice(params, "municipality", municipality_ids),
        "subregion": choice(params, "subregion", subregion_ids),
        "type": choice(params, "type", PLACE_TYPES),
        "q": normalize(query),
        "price_min": integer(params, "price_min", 0, 100_000_000),
        "price_max": integer(params, "price_max", 0, 100_000_000),
        "score_min": integer(params, "score_min", 0, 100),
        "interests": set(interests),
        "view": view,
        "page": integer(params, "page", 1, 100_000, 1),
        "page_size": integer(params, "page_size", 1, max_size, 20),
    }
    low, high = found["price_min"], found["price_max"]
    if low is not None and high is not None and low > high:
        raise invalid("price_min no puede superar price_max.")
    return found


def matches_price(place, low, high):
    """Con filtro de precio, un lugar sin estimación no coincide."""
    if low is None and high is None:
        return True
    if place["price_min"] is None:
        return False
    return (high is None or place["price_min"] <= high) and (
        low is None or place["price_max"] >= low
    )


def apply(places, criteria, municipality_subregions):
    def matches(p):
        return (
            criteria["municipality"] in (None, p["municipality_id"])
            and criteria["subregion"] in (None, municipality_subregions[p["municipality_id"]])
            and criteria["type"] in (None, p["place_type"])
            and (not criteria["q"] or criteria["q"] in normalize(p["name"]))
            and p["score"] >= (criteria["score_min"] or 0)
            and (not criteria["interests"] or criteria["interests"] & set(p["tags"]))
            and matches_price(p, criteria["price_min"], criteria["price_max"])
        )

    return [p for p in places if p["freshness"] != "closed" and matches(p)]


def by_information(place):
    """Primero lo que tiene más datos (PLAN D-29); a igualdad, por nombre."""
    return (-place["score"], place["name"].casefold(), place["id"])


def paginate(items, criteria, first=None):
    """`first` antepone un criterio al orden de las tarjetas."""
    if criteria["view"] == "card":
        key = by_information
        if first:
            key = lambda p: (first(p), by_information(p))  # noqa: E731
        items = sorted(items, key=key)
    start = (criteria["page"] - 1) * criteria["page_size"]
    page = items[start : start + criteria["page_size"]]
    if criteria["view"] == "map":
        page = [{key: p[key] for key in MAP_FIELDS} for p in page]
    return page
