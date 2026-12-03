"""Fotos y opiniones públicas de Google, vía SerpApi o SearchApi (PLAN D-45, D-48).

Todo el contenido de terceros vive en un solo archivo: borrar google_extras.json lo retira.
"""

import json
import re
from functools import lru_cache

from django.conf import settings

PATH = settings.BASE_DIR / "data" / "processed" / "google_extras.json"
PER_PLACE = 3
MAX_CHARS = 200
MIN_STARS = 4
CONTACT = re.compile(r"https?:|www\.|@|\d{7,}")


@lru_cache(maxsize=1)
def load():
    if not PATH.exists():
        return {}
    return json.loads(PATH.read_text(encoding="utf-8"))["places"]


def shorten(text):
    text = " ".join(text.split())
    if len(text) <= MAX_CHARS:
        return text
    return text[:MAX_CHARS].rsplit(" ", 1)[0] + "…"


def short_name(name):
    """«María Pérez Gómez» -> «María P.»: basta para atribuir sin exponer el nombre completo."""
    words = (name or "").split()
    if not words:
        return "Huésped"
    return f"{words[0]} {words[1][0]}." if len(words) > 1 else words[0]


def fragments(reviews):
    """Opiniones de 4 y 5 estrellas, con autor abreviado y sin datos de contacto."""
    kept = []
    for review in reviews:
        text = review.get("text") or review.get("snippet") or ""
        rating = review.get("rating") or 0
        if rating < MIN_STARS or len(text) < 30 or CONTACT.search(text):
            continue
        kept.append(
            {
                "author": short_name((review.get("user") or {}).get("name")),
                "rating": int(rating),
                "text": shorten(text),
                "date": review["iso_date"][:10],
            }
        )
        if len(kept) == PER_PLACE:
            break
    return kept


def reviews_for(place_id):
    """En el formato del servicio de reseñas."""
    entry = load().get(place_id, {})
    return [
        {
            "id": f"google:{place_id}:{number}",
            "place_id": place_id,
            "author_alias": review.get("author", "Huésped"),
            "rating": review["rating"],
            "text": review["text"],
            "date": review["date"],
            "source": entry.get("source") or "Google (vía SearchApi)",
            "is_demo": False,
        }
        for number, review in enumerate(entry.get("reviews", []))
    ]
