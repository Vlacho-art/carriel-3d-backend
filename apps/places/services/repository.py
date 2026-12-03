"""Lectura del snapshot places.json."""

import json
from datetime import date
from functools import lru_cache

from django.conf import settings

from apps.core.models import ApiError
from apps.places.services import freshness as fresh

SNAPSHOT_PATH = settings.BASE_DIR / "data" / "processed" / "places.json"


@lru_cache(maxsize=1)
def load_snapshot():
    if not SNAPSHOT_PATH.exists():
        raise ApiError("data_unavailable", "Los lugares todavía no están disponibles.", 503)
    return json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))


def current_places(today=None):
    """La vigencia se recalcula al leer: un snapshot envejece."""
    today = today or date.today()
    for place in load_snapshot()["places"]:
        checked = fresh.parse_date(place["last_check"])
        yield {**place, "freshness": fresh.freshness(checked, today)}


def merge_live(places, municipality_id, live):
    """Sustituye los lugares del municipio por los recientes y conserva su precio estimado."""
    prices = {p["id"]: (p["price_min"], p["price_max"]) for p in places}
    fresh_places = []
    for place in live:
        low, high = prices.get(place["id"], (None, None))
        fresh_places.append({**place, "price_min": low, "price_max": high})
    others = [p for p in places if p["municipality_id"] != municipality_id]
    return others + sorted(fresh_places, key=lambda p: (p["name"].casefold(), p["id"]))
