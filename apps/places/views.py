"""Vistas de lugares: validan y responden."""

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from apps.core.models import ApiError, DataStatus
from apps.geodata.services import boundaries
from apps.places.services import filters, repository


def meta():
    snapshot = repository.load_snapshot()
    return {
        "data_status": DataStatus.SNAPSHOT,
        "as_of": snapshot["as_of"],
        "attribution": snapshot["attribution"],
    }


@require_GET
def places(request):
    subregions = {m["id"]: m["subregion_id"] for m in boundaries.list_municipalities()}
    subregion_ids = {s["id"] for s in boundaries.read_seed()}
    criteria = filters.parse(request.GET, subregions, subregion_ids)
    found = filters.apply(repository.current_places(), criteria, subregions)
    return JsonResponse(
        {
            "count": len(found),
            "page": criteria["page"],
            "page_size": criteria["page_size"],
            "results": filters.paginate(found, criteria),
            **meta(),
        }
    )


@require_GET
def place_detail(request, place_id):
    place = next((p for p in repository.current_places() if p["id"] == place_id), None)
    if place is None:
        raise ApiError("not_found", "El lugar no existe.", 404)
    return JsonResponse({**place, **meta()})
