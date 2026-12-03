"""Presupuesto estimado (RF-12) con la mediana de las tarifas de referencia (PLAN D-25, D-30).

El alojamiento no usa modelo (ML-02 no cumple CA-10): solo entra si se elige un hospedaje
con tarifa publicada (PLAN D-46).
"""

import csv
import re
import statistics
import unicodedata
from functools import lru_cache

from django.conf import settings

from apps.core.models import ApiError

TARIFFS_PATH = settings.BASE_DIR / "data" / "seed" / "tariffs_reference.csv"
LEVELS = ("economy", "standard", "premium")
MIN_RECORDS = 3  # menos que esto no representa un municipio o una subregión
ORIGIN = "medellin"  # las tarifas de transporte son rutas desde Medellín

# rubro: (columna del CSV, cantidad según días y personas, supuesto que se muestra)
ITEMS = {
    "food": ("comida", lambda days, people: 3 * days * people, "3 platos por persona al día"),
    "activities": (
        "actividades",
        lambda days, people: days * people,
        "1 entrada por persona al día",
    ),
    "transport": (
        "transporte",
        lambda days, people: 2 * people,
        "ida y regreso desde Medellín por persona",
    ),
}


def plain(text):
    return unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()


def adult_fare(row):
    """Se presupuesta con tarifas de adulto sin afiliación."""
    notes = plain(row.get("notas"))
    if re.search(r"\bnin[oa]s?\b", notes) and "adulto" not in notes:
        return False
    return not re.search(r"(?<!no )\bafiliad", notes)


@lru_cache(maxsize=1)
def load_tariffs():
    if not TARIFFS_PATH.exists():
        raise ApiError("data_unavailable", "Las tarifas de referencia no están disponibles.", 503)
    with TARIFFS_PATH.open(encoding="utf-8-sig", newline="") as handle:
        return tuple(csv.DictReader(handle))


def references(rows, rubro, municipality):
    """Tarifas del municipio; si son pocas, de la subregión; si no, de todo Antioquia."""
    usable = [r for r in rows if r["rubro"] == rubro and int(r["precio_cop"]) > 0 and adult_fare(r)]
    for scope, column, value in (
        ("municipality", "municipio_id", municipality["id"]),
        ("subregion", "subregion_id", municipality["subregion_id"]),
    ):
        found = [r for r in usable if r[column] == value]
        if len(found) >= MIN_RECORDS:
            return scope, found
    return "department", usable


def item(rows, name, municipality, days, people):
    rubro, quantity, assumption = ITEMS[name]
    if name == "transport" and municipality["id"] == ORIGIN:
        return {"status": "not_applicable", "reason": "El viaje se calcula desde Medellín."}
    scope, found = references(rows, rubro, municipality)
    if len(found) < MIN_RECORDS:
        return {"status": "unavailable", "reason": "No hay suficientes tarifas de referencia."}
    prices = [int(r["precio_cop"]) for r in found]
    low, middle, high = statistics.quantiles(prices, n=4, method="inclusive")
    units = quantity(days, people)
    return {
        "status": "estimated",
        "min": round(low) * units,
        "mid": round(middle) * units,
        "max": round(high) * units,
        "unit_median": round(middle),
        "units": units,
        "assumption": assumption,
        "scope": scope,
        "records": len(found),
        "as_of": max(r["fecha_consulta"] for r in found),
    }


def estimate(municipality, days, people, level, rows=None, lodging=None):
    rows = load_tariffs() if rows is None else rows
    breakdown = {
        "lodging": lodging or {"status": "unavailable", "reason": "Sin alojamiento elegido."},
        **{name: item(rows, name, municipality, days, people) for name in ITEMS},
    }
    known = [part for part in breakdown.values() if part["status"] == "estimated"]
    if not known:
        raise ApiError("data_unavailable", "No hay tarifas para estimar este viaje.", 503)
    return {
        "municipality_id": municipality["id"],
        "days": days,
        "people": people,
        "level": level,
        "breakdown": breakdown,
        "total_min": sum(part["min"] for part in known),
        "total_mid": sum(part["mid"] for part in known),
        "total_max": sum(part["max"] for part in known),
        "excluded": [n for n, part in breakdown.items() if part["status"] == "unavailable"],
        "currency": "COP",
        "estimated": True,
        "model_version": f"referencia-{max(part['as_of'] for part in known if 'as_of' in part)}",
    }
