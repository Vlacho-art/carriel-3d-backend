"""Dominio del recomendador (dataclasses, sin ORM)."""

from dataclasses import dataclass


@dataclass
class Recommendation:
    place_id: str
    similarity: float  # 0-1
    reason: str
