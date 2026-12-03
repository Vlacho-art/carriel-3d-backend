"""Texto que describe cada lugar para ML-01: nombre, categoría y etiquetas."""

from apps.places.services.filters import normalize

INTEREST_LABELS = {
    "nature": "naturaleza",
    "culture": "cultura",
    "gastronomy": "gastronomía",
    "adventure": "aventura",
    "relax": "descanso",
}
TYPE_LABELS = {
    "lodging": "hospedaje",
    "attraction": "sitio",
    "activity": "actividad",
    "restaurant": "comida",
}
STOP_WORDS = ["de", "del", "la", "el", "los", "las", "en", "y", "a", "un", "una", "con", "para"]


def interest_text(interests):
    return " ".join(normalize(INTEREST_LABELS[i]) for i in sorted(interests))


def text(place):
    """La categoría y los intereses van repetidos para que pesen más que el nombre."""
    category = normalize(place["category"])
    interests = interest_text(place["tags"])
    parts = [
        normalize(place["name"]),
        category,
        category,
        interests,
        interests,
        TYPE_LABELS[place["place_type"]],
        normalize(place["description"] or ""),
    ]
    return " ".join(part for part in parts if part)
