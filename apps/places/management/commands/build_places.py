"""Genera data/processed/places.json (PLAN §7-A)."""

import json
import time
from collections import Counter
from dataclasses import asdict

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.core.models import ApiError
from apps.geodata.services import boundaries
from apps.places.services import overpass_pois, repository

PAUSE_SECONDS = 15  # uso justo de Overpass
RETRY_WAITS = (60, 180, 300)  # espera adicional cuando Overpass limita las consultas


class Command(BaseCommand):
    help = "Descarga los lugares de Antioquia y guarda el snapshot."

    def fetch(self, item):
        for wait in (*RETRY_WAITS, None):
            try:
                return overpass_pois.fetch_subregion(item["osm_relation"])
            except (ApiError, ValueError) as error:
                if wait is None:
                    raise CommandError(
                        f"{item['name']}: {error}. No se guarda un snapshot incompleto."
                    ) from error
                self.stdout.write(f"{item['name']}: reintento en {wait} s")
                time.sleep(wait)

    def handle(self, *args, **options):
        today = timezone.localdate()
        elements = []
        for number, item in enumerate(boundaries.read_seed()):
            time.sleep(PAUSE_SECONDS if number else 0)
            found = self.fetch(item)
            self.stdout.write(f"{item['name']}: {len(found)} elementos")
            elements.extend(found)
        index = overpass_pois.MunicipalityIndex(boundaries.load_snapshot())
        places = overpass_pois.clean(elements, index, today)
        snapshot = {
            "source": "OpenStreetMap",
            "license": "ODbL",
            "attribution": "© colaboradores de OpenStreetMap",
            "as_of": today.isoformat(),
            "places": [asdict(p) for p in places],
        }
        content = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))
        repository.SNAPSHOT_PATH.write_text(content, encoding="utf-8", newline="\n")
        repository.load_snapshot.cache_clear()
        counts = dict(Counter(p.place_type for p in places))
        self.stdout.write(f"{len(places)} lugares de {len(elements)} elementos: {counts}")
