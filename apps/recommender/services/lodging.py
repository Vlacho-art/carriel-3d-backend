"""Hospedajes con tarifa de referencia para el presupuesto (RF-12, PLAN D-46)."""

import math

from apps.core.models import ApiError
from apps.geodata.services import boundaries
from apps.places.services import featured, repository

MIN_OPTIONS = 3
PER_ROOM = 2  # las búsquedas de precio son para dos adultos


def priced():
    """Todos los hospedajes con precio de referencia, del catálogo y destacados."""
    rated = featured.ratings()
    found = [
        {
            **rated[p["id"]],
            "id": p["id"],
            "name": p["name"],
            "municipality_id": p["municipality_id"],
        }
        for p in repository.current_places()
        if p["place_type"] == "lodging" and rated.get(p["id"], {}).get("price_cop")
    ]
    data = featured.load()
    found += [
        {
            "id": f"destacado:{p['municipality_id']}:{p['name']}",
            "name": p["name"],
            "municipality_id": p["municipality_id"],
            "rating": p["rating"],
            "reviews": p["reviews"],
            "price_cop": p["price_cop"],
            "check_in": data.get("check_in"),
            "as_of": data["as_of"],
            "source": "Google (vía SerpApi)",
        }
        for p in data["places"]
        if p["place_type"] == "lodging" and p["price_cop"] and not p["place_id"]
    ]
    return found


def options(municipality):
    """Los del municipio; si son pocos, también los de su subregión."""
    towns = {m["id"]: m for m in boundaries.list_municipalities()}
    every = priced()
    local = [o for o in every if o["municipality_id"] == municipality["id"]]
    if len(local) < MIN_OPTIONS:
        local += [
            o
            for o in every
            if o["municipality_id"] != municipality["id"]
            and towns[o["municipality_id"]]["subregion_id"] == municipality["subregion_id"]
        ]
    ordered = sorted(
        local, key=lambda o: (o["municipality_id"] != municipality["id"], -(o["reviews"] or 0))
    )
    return [{**o, "municipality_name": towns[o["municipality_id"]]["name"]} for o in ordered]


def cost(municipality, option_id, days, people):
    """Parte «alojamiento» del presupuesto con el hospedaje elegido."""
    chosen = next((o for o in options(municipality) if o["id"] == option_id), None)
    if chosen is None:
        raise ApiError("invalid_parameter", "Ese hospedaje no tiene tarifa en esta zona.", 400)
    nights = max(days - 1, 1)
    rooms = math.ceil(people / PER_ROOM)
    total = chosen["price_cop"] * nights * rooms
    return {
        "status": "estimated",
        "min": total,
        "mid": total,
        "max": total,
        "unit_price": chosen["price_cop"],
        "nights": nights,
        "rooms": rooms,
        "lodging": chosen,
    }
