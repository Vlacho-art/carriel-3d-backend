"""Vistas de geografía: validan y responden."""

from dataclasses import asdict

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from apps.core.models import DataStatus
from apps.geodata.services import boundaries as service
from apps.geodata.services import terrain as terrain_service
from apps.geodata.services import weather as weather_service
from apps.places.models import PLACE_TYPES
from apps.places.services import repository as places_repository


def meta():
    snapshot = service.load_snapshot()
    return {
        "data_status": DataStatus.SNAPSHOT,
        "as_of": snapshot["as_of"],
        "attribution": snapshot["attribution"],
    }


def add_elevation(items):
    """Altura en el punto representativo del municipio (no en su cabecera).

    Sin relieve disponible queda en null: el resto de la lista sigue funcionando.
    """
    if not terrain_service.SNAPSHOT_PATH.exists():
        return
    grid, bbox = terrain_service.load_grid(), terrain_service.load_snapshot()["bbox"]
    for item in items:
        centroid = item["centroid"]
        item["elevation_m"] = terrain_service.elevation_at(
            grid, bbox, centroid["lat"], centroid["lon"]
        )


@require_GET
def terrain(request):
    return JsonResponse({**terrain_service.load_snapshot(), "data_status": DataStatus.SNAPSHOT})


@require_GET
def boundaries(request):
    return JsonResponse({**service.load_snapshot(), "data_status": DataStatus.SNAPSHOT})


@require_GET
def municipalities(request):
    items = service.list_municipalities(request.GET.get("subregion"))
    add_elevation(items)
    return JsonResponse({"count": len(items), "results": items, **meta()})


def place_counts(municipality_id):
    """Conteo por tipo, o None si el snapshot de lugares no está disponible."""
    if not places_repository.SNAPSHOT_PATH.exists():
        return None
    counts = dict.fromkeys(PLACE_TYPES, 0)
    for place in places_repository.current_places():
        if place["municipality_id"] == municipality_id:
            counts[place["place_type"]] += 1
    return counts


@require_GET
def municipality_detail(request, municipality_id):
    item = service.find_municipality(municipality_id)
    add_elevation([item])
    return JsonResponse({**item, "place_counts": place_counts(municipality_id), **meta()})


@require_GET
def weather(request, municipality_id):
    item = service.find_municipality(municipality_id)
    data, status = weather_service.get_weather(item)
    return JsonResponse(
        {**asdict(data), "data_status": status, "attribution": weather_service.ATTRIBUTION}
    )
