"""Dominio de reseñas (dataclass, sin ORM)."""

from dataclasses import dataclass


@dataclass
class Review:
    id: str
    place_id: str
    rating: int  # 1-5
    text: str
    author_alias: str
    date: str  # AAAA-MM-DD
    source: str  # origen de la reseña (RN-07); las del visitante no pasan por aquí
    is_demo: bool
