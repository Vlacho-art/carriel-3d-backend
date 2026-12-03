"""Dominio de cultura y gastronomía (dataclasses, sin ORM)."""

from dataclasses import dataclass


@dataclass
class CultureNote:
    municipality_id: str
    title: str
    extract: str
    source_url: str
    license: str


@dataclass
class Dish:
    id: str
    name: str
    description: str
    source: str
    license: str
    municipality_id: str | None = None
    subregion_id: str | None = None  # None en ambos: típico de todo Antioquia
