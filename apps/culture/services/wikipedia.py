"""Cultura desde Wikipedia en español (API-02) con respaldo versionado."""

import json
from functools import lru_cache
from urllib.parse import quote

from django.conf import settings

from apps.core import cache as core_cache
from apps.core import http_client
from apps.core.models import ApiError, DataStatus
from apps.culture.models import CultureNote

LICENSE = "CC BY-SA 4.0"
ATTRIBUTION = "Textos de Wikipedia en español, CC BY-SA 4.0"
SUMMARY_URL = "https://es.wikipedia.org/api/rest_v1/page/summary/"
SEED_DIR = settings.BASE_DIR / "data" / "seed"


def summary_url(title):
    return SUMMARY_URL + quote(title.replace(" ", "_"), safe="")


@lru_cache(maxsize=1)
def seed():
    return json.loads((SEED_DIR / "culture_seed.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def gastronomy():
    return json.loads((SEED_DIR / "gastronomy.json").read_text(encoding="utf-8"))


def dishes_for(municipality):
    """Platos del municipio, de su subregión o de todo el departamento."""
    return [
        dish
        for dish in gastronomy()["dishes"]
        if dish["municipality_id"] in (None, municipality["id"])
        and dish["subregion_id"] in (None, municipality["subregion_id"])
    ]


def fetch(municipality_id, title):
    try:
        data = http_client.request("GET", summary_url(title), retries=0).json()
        return CultureNote(
            municipality_id=municipality_id,
            title=data["title"],
            extract=data["extract"],
            source_url=data["content_urls"]["desktop"]["page"],
            license=LICENSE,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ApiError("upstream_unavailable", "La cultura no está disponible.", 502) from error


def get_note(municipality_id):
    """Devuelve (nota, estado, fecha). Sin artículo propio o sin servicio, usa la semilla."""
    entry = seed()["notes"][municipality_id]
    fallback = {key: value for key, value in entry.items() if key != "own_article"}
    note = {"municipality_id": municipality_id, **fallback}
    if not entry["own_article"]:
        return note, DataStatus.SNAPSHOT, seed()["as_of"]
    try:
        live = core_cache.get_or_set(
            f"culture:{municipality_id}",
            core_cache.TTL_CULTURE,
            lambda: fetch(municipality_id, entry["title"]),
        )
    except ApiError:
        return note, DataStatus.SNAPSHOT, seed()["as_of"]
    return live, DataStatus.LIVE, None
