"""Genera google_extras.json a partir de la caché de build_ratings y pide las reseñas.

Las fotos salen de la caché (0 consultas); cada hotel con reseñas cuesta 1 consulta.
"""

import json
from collections import defaultdict

from django.core.management.base import BaseCommand

from apps.places.services import extras, featured, repository, searchapi

PRIORITY = ("jardin", "guatape", "santa-fe-de-antioquia", "medellin")


class Command(BaseCommand):
    help = "Fotos y fragmentos de reseñas de hoteles destacados."

    def add_arguments(self, parser):
        parser.add_argument("--hotels", type=int, default=40, help="hoteles con reseñas")
        parser.add_argument("--per-town", type=int, default=6, help="en municipios prioritarios")

    def cached_hotels(self, places):
        found = {}
        for path in sorted(searchapi.CACHE_DIR.glob("google_hotels-*.json")):
            for item in json.loads(path.read_text(encoding="utf-8")).get("properties", []):
                point = item.get("gps_coordinates")
                if not (point and item.get("name") and item.get("data_id")):
                    continue
                spot = (point["latitude"], point["longitude"])
                place_id = featured.match(item["name"], spot, "lodging", places)
                if place_id:
                    images = item.get("images") or [{}]
                    found[place_id] = {
                        "data_id": item["data_id"],
                        "image": images[0].get("thumbnail"),
                        "reviews": item.get("reviews") or 0,
                    }
        return found

    def handle(self, *args, hotels, per_town, **options):
        places = [p for p in repository.current_places() if p["place_type"] == "lodging"]
        town = {p["id"]: p["municipality_id"] for p in places}
        found = self.cached_hotels(places)
        by_town = defaultdict(list)
        for place_id in sorted(found, key=lambda k: -found[k]["reviews"]):
            by_town[town[place_id]].append(place_id)
        chosen = [i for name in PRIORITY for i in by_town[name][:per_town]]
        chosen += [ids[0] for name, ids in by_town.items() if name not in PRIORITY]
        client = searchapi.Client(hotels)
        result = {k: {"image": v["image"], "reviews": []} for k, v in found.items()}
        for place_id in chosen[:hotels]:
            try:
                data = client.search(
                    {
                        "engine": "google_maps_reviews",
                        "data_id": found[place_id]["data_id"],
                        "hl": "es",
                    }
                )
            except RuntimeError as error:
                self.stdout.write(f"{place_id}: {error}")
                continue
            result[place_id]["reviews"] = extras.fragments(data.get("reviews", []))
        payload = json.dumps({"places": result}, ensure_ascii=False, indent=1)
        extras.PATH.write_text(payload + "\n", encoding="utf-8", newline="\n")
        extras.load.cache_clear()
        with_text = sum(bool(v["reviews"]) for v in result.values())
        self.stdout.write(
            f"{len(result)} hoteles, {with_text} con reseñas; consultas nuevas: {client.used}"
        )
