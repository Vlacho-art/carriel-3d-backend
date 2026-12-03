"""Dominio geográfico (dataclasses, sin ORM)."""

from dataclasses import dataclass


@dataclass
class Subregion:
    id: str
    name: str
    municipality_ids: list[str]


@dataclass
class Municipality:
    id: str
    name: str
    subregion_id: str
    centroid: dict  # {"lat": float, "lon": float}
    elevation_m: float | None = None  # altura en el punto representativo (terreno)
