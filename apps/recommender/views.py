"""Vistas de recomendaciones (RF-13)."""

from dataclasses import asdict

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from apps.core.models import ApiError
from apps.geodata.services import boundaries
from apps.places.services import filters, repository
from apps.recommender.ml import content_based
from apps.recommender.services import budget, lodging


def respond(items, model):
    return JsonResponse(
        {
            "results": [asdict(item) for item in items],
            "count": len(items),
            "model_version": model["as_of"],
        }
    )


@require_GET
def recommendations(request):
    interests = {i for i in request.GET.get("interests", "").split(",") if i}
    if not interests or not interests <= set(filters.INTERESTS):
        raise ApiError(
            "invalid_parameter", "interests es obligatorio y de la lista permitida.", 400
        )
    ids = {m["id"] for m in boundaries.list_municipalities()}
    municipality = filters.choice(request.GET, "municipality", ids)
    model = content_based.load_model()
    places = repository.current_places()
    return respond(content_based.by_interests(model, places, interests, municipality), model)


@require_GET
def similar(request, place_id):
    model = content_based.load_model()
    return respond(content_based.similar(model, repository.current_places(), place_id), model)


@require_GET
def budget_estimate(request):
    municipality = request.GET.get("municipality")
    if not municipality:
        raise ApiError("invalid_parameter", "municipality es obligatorio.", 400)
    days = filters.integer(request.GET, "days", 1, 30)
    people = filters.integer(request.GET, "people", 1, 20)
    if days is None or people is None:
        raise ApiError("invalid_parameter", "days y people son obligatorios.", 400)
    level = filters.choice(request.GET, "level", budget.LEVELS, "standard")
    found = boundaries.find_municipality(municipality)
    chosen = request.GET.get("lodging")
    cost = lodging.cost(found, chosen, days, people) if chosen else None
    return JsonResponse(budget.estimate(found, days, people, level, lodging=cost))


@require_GET
def lodging_options(request):
    municipality = request.GET.get("municipality")
    if not municipality:
        raise ApiError("invalid_parameter", "municipality es obligatorio.", 400)
    found = boundaries.find_municipality(municipality)
    return JsonResponse({"results": lodging.options(found)})
