"""Vistas de lugares: validan y responden."""

from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_GET

from apps.core.models import ApiError, DataStatus
from apps.geodata.services import boundaries
from apps.places.services import extras, featured, filters, live_refresh, media, photos, repository


def meta():
    snapshot = repository.load_snapshot()
    return {
        "data_status": DataStatus.SNAPSHOT,
        "as_of": snapshot["as_of"],
        "attribution": snapshot["attribution"],
    }


def verified_first():
    """Hospedajes con reseñas y calificación publicadas primero; el resto no cambia."""
    rated, texts = featured.ratings(), extras.load()

    def key(place):
        lodging = place["place_type"] == "lodging"
        reviewed = lodging and bool(texts.get(place["id"], {}).get("reviews"))
        return (not reviewed, not (lodging and place["id"] in rated))

    return key


def page_of(found, criteria, view):
    results = filters.paginate(found, criteria, verified_first())
    return (
        results
        if view == "map"
        else [featured.attach_rating(photos.attach(p, media.path_of)) for p in results]
    )


@require_GET
def places(request):
    subregions = {m["id"]: m["subregion_id"] for m in boundaries.list_municipalities()}
    subregion_ids = {s["id"] for s in boundaries.read_seed()}
    criteria = filters.parse(request.GET, subregions, subregion_ids)
    available, status = list(repository.current_places()), {}
    municipality = criteria["municipality"]
    live = live_refresh.refresh(municipality) if municipality else None
    if live:
        available = repository.merge_live(available, municipality, live["places"])
        status = {"data_status": DataStatus.LIVE, "as_of": live["as_of"]}
    found = filters.apply(available, criteria, subregions)
    return JsonResponse(
        {
            "count": len(found),
            "page": criteria["page"],
            "page_size": criteria["page_size"],
            "results": page_of(found, criteria, request.GET.get("view")),
            **meta(),
            **status,
        }
    )


@require_GET
def featured_places(request):
    subregion = request.GET.get("subregion", "")
    if subregion not in {s["id"] for s in boundaries.read_seed()}:
        raise ApiError("invalid_parameter", "La subregión no existe.", 400)
    return JsonResponse(featured.by_subregion(subregion, media.path_of))


@require_GET
def place_detail(request, place_id):
    place = next((p for p in repository.current_places() if p["id"] == place_id), None)
    if place is None:
        ids = [m["id"] for m in boundaries.list_municipalities()]
        place = live_refresh.cached_place(place_id, ids)
    if place is None:
        raise ApiError("not_found", "El lugar no existe.", 404)
    return JsonResponse({**featured.attach_rating(photos.attach(place, media.path_of)), **meta()})


@require_GET
def photo(request, key):
    content, kind = media.fetch(key)
    response = HttpResponse(content, content_type=kind)
    response["Cache-Control"] = "public, max-age=86400"
    # El frontend está en otro origen.
    response["Cross-Origin-Resource-Policy"] = "cross-origin"
    return response
