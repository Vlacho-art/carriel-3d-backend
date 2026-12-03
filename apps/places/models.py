"""Dominio de lugares (dataclass, sin ORM)."""

from dataclasses import dataclass

PLACE_TYPES = ("lodging", "attraction", "activity", "restaurant")
INTERESTS = ("nature", "culture", "gastronomy", "adventure", "relax")


@dataclass
class Place:
    id: str  # osm:tipo/número
    name: str
    place_type: str
    category: str
    municipality_id: str
    lat: float
    lon: float
    tags: list[str]  # intereses (INTERESTS)
    score: int  # 0-100: información disponible, no es una opinión (PLAN D-22)
    freshness: str  # current | verify | closed
    last_check: str  # AAAA-MM-DD
    description: str | None = None
    price_min: int | None = None  # COP estimado; lo calcula ML-02 (T14)
    price_max: int | None = None
    source: str = "OpenStreetMap"
