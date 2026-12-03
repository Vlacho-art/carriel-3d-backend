"""Opiniones públicas de hoteles y sitios para google_extras.json (PLAN D-48).

Identifica cada lugar con la caché de las otras cargas; cada lugar nuevo cuesta 1 consulta de
SerpApi (2 si primero hay que buscarlo). Nunca se ejecuta por una visita.
"""

import json

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.geodata.services import boundaries
from apps.places.services import extras, featured, repository, searchapi, serpapi

PRIORITY = ("jardin", "guatape", "santa-fe-de-antioquia", "medellin")


def cached(folder, engine, key):
    for path in sorted(folder.glob(f"{engine}-*.json")):
        yield from json.loads(path.read_text(encoding="utf-8")).get(key, [])


def spot(item):
    point = item.get("gps_coordinates")
    return (point["latitude"], point["longitude"]) if point else None


class Command(BaseCommand):
    help = "Carga opiniones públicas de hoteles y sitios (con caché)."

    def add_arguments(self, parser):
        parser.add_argument("--max-new", type=int, default=150, help="tope de consultas nuevas")

    def targets(self):
        """{id: datos} de destacados, y de hoteles y sitios del catálogo hallados en caché."""
        places = list(repository.current_places())
        town = {p["id"]: p["municipality_id"] for p in places}
        found = {}

        def add(place_id, municipality, **data):
            entry = found.setdefault(
                place_id, {"municipality_id": municipality, "data_id": None, "image": None}
            )
            entry.update({k: v for k, v in data.items() if v and not entry.get(k)})

        hotels = list(cached(searchapi.CACHE_DIR, "google_hotels", "properties"))
        sights = list(cached(serpapi.CACHE_DIR, "google_maps", "local_results"))
        for item in hotels:
            if item.get("data_id") and item.get("name") and spot(item):
                place_id = featured.match(item["name"], spot(item), "lodging", places)
                if place_id:
                    image = (item.get("images") or [{}])[0].get("thumbnail")
                    add(
                        place_id,
                        town[place_id],
                        data_id=item["data_id"],
                        image=image,
                        count=item.get("reviews"),
                    )
        for item in sights:
            if item.get("data_id") and spot(item):
                place_id = featured.match(item["title"], spot(item), "attraction", places)
                if place_id:
                    add(
                        place_id,
                        town[place_id],
                        data_id=item["data_id"],
                        rating=item.get("rating"),
                        count=item.get("reviews"),
                    )
        names = {i["title"].casefold(): i["data_id"] for i in sights if i.get("data_id")}
        names |= {i["name"].casefold(): i["data_id"] for i in hotels if i.get("data_id")}
        for place in featured.load()["places"]:
            add(
                featured.key_of(place),
                place["municipality_id"],
                name=place["name"],
                data_id=names.get(place["name"].casefold()),
                count=place["reviews"],
                featured=True,
            )
        return found

    def find(self, client, name, municipality):
        data = client.search(
            {
                "engine": "google_maps",
                "type": "search",
                "hl": "es",
                "gl": "co",
                "q": f"{name}, {municipality}, Antioquia",
            }
        )
        first = data.get("place_results") or (data.get("local_results") or [{}])[0]
        title = first.get("title", "")
        return first.get("data_id") if featured.similar(title, name) else None

    def reviews(self, client, data_id):
        # Reutiliza lo ya descargado de SearchApi.
        probe = {"engine": "google_maps_reviews", "data_id": data_id, "hl": "es"}
        if searchapi.cache_path(probe).exists():
            return searchapi.Client(0).search(probe), "SearchApi"
        return client.search(probe), "SerpApi"

    def handle(self, *args, max_new, **options):
        towns = {m["id"]: m["name"] for m in boundaries.list_municipalities()}
        client = serpapi.Client(max_new)
        today = timezone.localdate().isoformat()
        found = self.targets()
        # Primero destacados, luego municipios de la demostración y lo más reseñado.
        order = sorted(
            found,
            key=lambda k: (
                not found[k].get("featured"),
                found[k]["municipality_id"] not in PRIORITY,
                -(found[k].get("count") or 0),
            ),
        )
        previous, result = extras.load(), {}
        for place_id in order:
            item = found[place_id]
            entry = {"image": item["image"], "reviews": [], "source": None}
            if item.get("rating") and item.get("count"):
                entry["rating"] = {
                    "rating": item["rating"],
                    "reviews": item["count"],
                    "price_cop": None,
                    "check_in": None,
                    "as_of": today,
                    "source": "Google (vía SerpApi)",
                }
            try:
                data_id = item["data_id"] or self.find(
                    client, item["name"], towns[item["municipality_id"]]
                )
                if data_id:
                    data, provider = self.reviews(client, data_id)
                    entry["reviews"] = extras.fragments(data.get("reviews", []))
                    entry["source"] = f"Google (vía {provider})"
            except RuntimeError as error:
                self.stderr.write(f"{place_id}: {error}")
                entry = previous.get(place_id, entry)
            result[place_id] = entry
        payload = json.dumps({"places": result}, ensure_ascii=False, indent=1)
        extras.PATH.write_text(payload + "\n", encoding="utf-8", newline="\n")
        extras.load.cache_clear()
        with_text = sum(bool(v["reviews"]) for v in result.values())
        self.stdout.write(
            f"{len(result)} lugares, {with_text} con opiniones; consultas nuevas: {client.used}"
        )
