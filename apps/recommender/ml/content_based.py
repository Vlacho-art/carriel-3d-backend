"""ML-01: TF-IDF y similitud coseno sobre los lugares (RF-13)."""

from functools import lru_cache

import joblib
from django.conf import settings

from apps.core.models import ApiError
from apps.recommender.ml import features
from apps.recommender.models import Recommendation

MODEL_PATH = settings.BASE_DIR / "data" / "models" / "recommender.joblib"
MIN_CANDIDATES = 3  # RN-10
LIMIT = 10


def train(places, as_of):
    # scikit-learn se importa solo al usarlo (PLAN §13: memoria de Render)
    from sklearn.feature_extraction.text import TfidfVectorizer

    vectorizer = TfidfVectorizer(stop_words=features.STOP_WORDS, ngram_range=(1, 2), min_df=2)
    matrix = vectorizer.fit_transform([features.text(p) for p in places])
    return {
        "vectorizer": vectorizer,
        "matrix": matrix,
        "rows": {p["id"]: row for row, p in enumerate(places)},
        "as_of": as_of,
    }


@lru_cache(maxsize=1)
def load_model():
    """Solo carga el archivo versionado en este repositorio."""
    if not MODEL_PATH.exists():
        raise ApiError("data_unavailable", "Las recomendaciones no están disponibles.", 503)
    return joblib.load(MODEL_PATH)


def ranked(model, query, candidates, reason, limit):
    """Ordena por similitud más información disponible (0-1 cada una, PLAN D-26).

    Solo con la similitud ganaban los nombres cortos sin datos, a menudo mal etiquetados.
    """
    if len(candidates) < MIN_CANDIDATES:
        return []
    rows = [model["rows"][p["id"]] for p in candidates]
    # Los vectores TF-IDF están normalizados: el producto punto es el coseno.
    scores = (model["matrix"][rows] @ query.T).toarray().ravel()
    order = sorted(
        range(len(candidates)),
        key=lambda i: (
            -round(float(scores[i]) + candidates[i]["score"] / 100, 4),
            candidates[i]["id"],
        ),
    )
    return [
        Recommendation(
            place_id=candidates[i]["id"],
            similarity=round(min(max(float(scores[i]), 0.0), 1.0), 4),
            reason=reason(candidates[i]),
        )
        for i in order[:limit]
    ]


def known(model, places):
    return [p for p in places if p["id"] in model["rows"] and p["freshness"] != "closed"]


def by_interests(model, places, interests, municipality=None, limit=LIMIT):
    candidates = [
        p
        for p in known(model, places)
        if interests & set(p["tags"]) and municipality in (None, p["municipality_id"])
    ]

    def reason(place):
        shared = sorted(interests & set(place["tags"]))
        names = " y ".join(features.INTEREST_LABELS[i] for i in shared)
        return f"Coincide con tu interés en {names}: {place['category']}."

    query = model["vectorizer"].transform([features.interest_text(interests)])
    return ranked(model, query, candidates, reason, limit)


def similar(model, places, place_id, limit=LIMIT):
    available = known(model, places)
    base = next((p for p in available if p["id"] == place_id), None)
    if base is None:
        raise ApiError("not_found", "El lugar no existe o aún no tiene recomendaciones.", 404)
    candidates = [
        p
        for p in available
        if p["place_type"] == base["place_type"]
        and p["id"] != place_id
        and p["name"].casefold() != base["name"].casefold()
    ]

    def reason(place):
        if place["category"] == base["category"]:
            shared = f"también es {place['category'].lower()}"
        else:
            shared = f"es {place['category'].lower()}, del mismo tipo de plan"
        if place["municipality_id"] == base["municipality_id"]:
            shared += " en el mismo municipio"
        return f"Se parece a {base['name']}: {shared}."

    query = model["matrix"][model["rows"][place_id]]
    return ranked(model, query, candidates, reason, limit)
