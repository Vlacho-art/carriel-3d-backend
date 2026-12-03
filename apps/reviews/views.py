"""Vista de reseñas de un lugar (RF-11)."""

from dataclasses import asdict

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from apps.places.services import extras
from apps.reviews.services import seed_reader


@require_GET
def reviews(request, place_id):
    found, average = seed_reader.for_place(place_id)
    results = [asdict(r) for r in found] + extras.reviews_for(place_id)
    return JsonResponse({"results": results, "count": len(results), "average": average})
