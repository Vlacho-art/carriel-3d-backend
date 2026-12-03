"""Vistas de geografía: validan y responden."""

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from apps.core.models import DataStatus
from apps.geodata.services import boundaries as service
from apps.geodata.services import terrain as terrain_service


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
