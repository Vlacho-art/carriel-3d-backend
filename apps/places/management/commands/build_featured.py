"""Genera data/processed/featured.json con SerpApi: 2 consultas por subregión, con caché."""

import json
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.geodata.services import boundaries
from apps.places.services import featured, overpass_pois, repository, serpapi


class Command(BaseCommand):
    help = "Carga los lugares destacados desde SerpApi (no se usa en cada visita)."

    def add_arguments(self, parser):
        parser.add_argument("--max-new", type=int, default=20, help="tope de consultas nuevas")
        parser.add_argument("--check-in", help="AAAA-MM-DD; por defecto, un martes a ~60 días")

    def handle(self, *args, max_new, check_in, **options):
        today = timezone.localdate()
        if not check_in:
            day = today + timedelta(days=60)
            check_in = (day + timedelta(days=(1 - day.weekday()) % 7)).isoformat()
        check_out = (timezone.datetime.fromisoformat(check_in) + timedelta(days=1)).date()
        common = {"gl": "co", "hl": "es"}
        client = serpapi.Client(max_new)
        index = overpass_pois.MunicipalityIndex(boundaries.load_snapshot())
        subregions = {m["id"]: m["subregion_id"] for m in boundaries.list_municipalities()}
        places = list(repository.current_places())
        found = []
        for subregion, town in featured.ANCHORS.items():
            try:
                hotels = client.search(
                    {
                        **common,
                        "engine": "google_hotels",
                        "q": f"hoteles en {town}, Antioquia",
                        "check_in_date": check_in,
                        "check_out_date": check_out.isoformat(),
                        "currency": "COP",
                    }
                )
                sights = client.search(
                    {
                        **common,
                        "engine": "google_maps",
                        "type": "search",
                        "q": f"atractivos turísticos en {town}, Antioquia",
                    }
                )
            except RuntimeError as error:
                raise CommandError(str(error)) from error
            for place_type, items in (
                ("lodging", [featured.lodging(i) for i in hotels.get("properties", [])]),
                ("attraction", [featured.attraction(i) for i in sights.get("local_results", [])]),
            ):
                chosen = featured.select(items, place_type, subregion, index, subregions, places)
                found.extend(chosen)
                self.stdout.write(f"{subregion} {place_type}: {len(chosen)}")
        snapshot = {
            "source": "Google (vía SerpApi)",
            "as_of": today.isoformat(),
            "check_in": check_in,
            "places": found,
        }
        featured.PATH.write_text(
            json.dumps(snapshot, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
        )
        featured.load.cache_clear()
        self.stdout.write(f"{len(found)} destacados; consultas nuevas: {client.used}")
