"""Genera data/processed/ratings.json con SearchApi: una consulta por municipio, con caché.

Solo guarda hechos (calificación, reseñas, precio) de hospedajes que ya están en el
catálogo; las fotos y textos de los resultados son de terceros y no se publican.
"""

import json
from collections import Counter
from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.geodata.services import boundaries
from apps.places.services import featured, repository, searchapi

PATH = featured.RATINGS_PATH


class Command(BaseCommand):
    help = "Carga calificaciones y precios de referencia desde SearchApi."

    def add_arguments(self, parser):
        parser.add_argument("--towns", type=int, default=24, help="municipios a consultar")
        parser.add_argument("--max-new", type=int, default=25, help="tope de consultas nuevas")
        parser.add_argument("--check-in", default="2027-02-02")

    def handle(self, *args, towns, max_new, check_in, **options):
        places = [p for p in repository.current_places() if p["place_type"] == "lodging"]
        names = {m["id"]: m["name"] for m in boundaries.list_municipalities()}
        top = Counter(p["municipality_id"] for p in places).most_common(towns)
        check_out = (date.fromisoformat(check_in) + timedelta(days=1)).isoformat()
        client = searchapi.Client(max_new)
        today = timezone.localdate().isoformat()
        ratings = {}
        for municipality, _ in top:
            try:
                data = client.search(
                    {
                        "engine": "google_hotels",
                        "q": f"hoteles en {names[municipality]}, Antioquia",
                        "check_in_date": check_in,
                        "check_out_date": check_out,
                        "currency": "COP",
                        "gl": "co",
                        "hl": "es",
                    }
                )
            except RuntimeError as error:
                self.stdout.write(f"{municipality}: {error}")
                if "tope" in str(error) or "Falta" in str(error):
                    raise CommandError(str(error)) from error
                continue
            found = 0
            for item in data.get("properties", []):
                point = item.get("gps_coordinates")
                if not (point and item.get("name") and item.get("rating") and item.get("reviews")):
                    continue
                spot = (point["latitude"], point["longitude"])
                place_id = featured.match(item["name"], spot, "lodging", places)
                if place_id:
                    ratings[place_id] = {
                        "rating": item["rating"],
                        "reviews": item["reviews"],
                        "price_cop": (item.get("price_per_night") or {}).get("extracted_price"),
                        "check_in": check_in,
                        "as_of": today,
                        "source": "Google (vía SearchApi)",
                    }
                    found += 1
            self.stdout.write(f"{municipality}: {found}")
        payload = json.dumps({"ratings": ratings}, ensure_ascii=False, indent=1)
        PATH.write_text(payload + "\n", encoding="utf-8", newline="\n")
        featured.ratings.cache_clear()
        self.stdout.write(f"{len(ratings)} hospedajes; consultas nuevas: {client.used}")
