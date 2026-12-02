"""Vistas de geografía: validan y responden."""

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from apps.core.models import DataStatus
from apps.geodata.services import boundaries as service


def meta():
    snapshot = service.load_snapshot()
    return {
        "data_status": DataStatus.SNAPSHOT,
        "as_of": snapshot["as_of"],
        "attribution": snapshot["attribution"],
    }


@require_GET
def boundaries(request):
    return JsonResponse({**service.load_snapshot(), "data_status": DataStatus.SNAPSHOT})


@require_GET
def municipalities(request):
    items = service.list_municipalities(request.GET.get("subregion"))
    return JsonResponse({"count": len(items), "results": items, **meta()})
