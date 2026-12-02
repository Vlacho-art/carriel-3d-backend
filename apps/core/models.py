"""Tipos de dominio de infraestructura (dataclasses, sin ORM)."""

from dataclasses import dataclass
from enum import StrEnum


class DataStatus(StrEnum):
    """Origen de los datos entregados (RF-14)."""

    LIVE = "live"
    SNAPSHOT = "snapshot"


@dataclass
class ApiError(Exception):
    """Error que se responde como {"error": {"code", "message"}}."""

    code: str
    message: str
    status: int = 400

    def to_dict(self):
        return {"error": {"code": self.code, "message": self.message}}
