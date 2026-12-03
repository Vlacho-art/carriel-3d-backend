"""Lee y valida las reseñas semilla. Una reseña sin fuente no se publica (RN-07, NN-09)."""

import json
from dataclasses import fields
from datetime import date
from functools import lru_cache

from django.conf import settings

from apps.reviews.models import Review

SEED_PATH = settings.BASE_DIR / "data" / "seed" / "reviews_seed.json"
NAMES = {field.name for field in fields(Review)}


def parse(item):
    """Devuelve la reseña o lanza ValueError explicando qué falta."""
    if not isinstance(item, dict) or set(item) != NAMES:
        raise ValueError(f"una reseña necesita exactamente: {', '.join(sorted(NAMES))}")
    for name in ("id", "place_id", "text", "author_alias", "source"):
        if not isinstance(item[name], str) or not item[name].strip():
            raise ValueError(f"{name} no puede estar vacío")
    if type(item["rating"]) is not int or not 1 <= item["rating"] <= 5:
        raise ValueError("rating debe ser un entero de 1 a 5")
    if type(item["is_demo"]) is not bool:
        raise ValueError("is_demo debe ser verdadero o falso")
    date.fromisoformat(item["date"])
    return Review(**item)


@lru_cache(maxsize=1)
def load_reviews():
    if not SEED_PATH.exists():
        return ()
    data = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    return tuple(parse(item) for item in data["reviews"])


def for_place(place_id):
    """Reseñas del lugar, recientes primero. Las DEMO no entran en el promedio."""
    found = sorted(
        (r for r in load_reviews() if r.place_id == place_id), key=lambda r: r.date, reverse=True
    )
    real = [r.rating for r in found if not r.is_demo]
    return found, round(sum(real) / len(real), 1) if real else None
