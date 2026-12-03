"""Vista de cultura y platos de un municipio (RF-10)."""

from dataclasses import asdict, is_dataclass

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from apps.culture.services import wikipedia
from apps.geodata.services import boundaries


@require_GET
def culture(request, municipality_id):
    municipality = boundaries.find_municipality(municipality_id)
    note, status, as_of = wikipedia.get_note(municipality_id)
    return JsonResponse(
        {
            "note": asdict(note) if is_dataclass(note) else note,
            "dishes": wikipedia.dishes_for(municipality),
            "data_status": status,
            "as_of": as_of,
            "attribution": wikipedia.ATTRIBUTION,
        }
    )
