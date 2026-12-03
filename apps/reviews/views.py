"""Vista de reseñas de un lugar (RF-11)."""

from dataclasses import asdict

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from apps.reviews.services import seed_reader


@require_GET
def reviews(request, place_id):
    found, average = seed_reader.for_place(place_id)
    return JsonResponse(
        {"results": [asdict(r) for r in found], "count": len(found), "average": average}
    )
