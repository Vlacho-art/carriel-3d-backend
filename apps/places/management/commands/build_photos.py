"""Genera data/processed/photos.json con las fotos libres enlazadas desde OpenStreetMap."""

import json
import time

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.core import http_client
from apps.core.models import ApiError
from apps.culture.management.commands.build_emblematic import get, photo_of
from apps.places.services import photos, repository

QUERY = (
    '[out:json][timeout:180];area["ISO3166-2"="CO-ANT"]->.a;('
    'nwr(area.a)["name"]["wikimedia_commons"];'
    'nwr(area.a)["name"]["image"];'
    'nwr(area.a)["name"]["wikidata"];'
    ");out tags;"
)
WIKIDATA = "https://www.wikidata.org/w/api.php"
WIDTH = 500  # ancho estándar de miniatura en Wikimedia


class Command(BaseCommand):
    help = "Busca fotos libres para los lugares del catálogo."

    def wikidata_images(self, ids):
        found = {}
        for start in range(0, len(ids), 50):
            answer = get(
                WIKIDATA,
                action="wbgetentities",
                format="json",
                ids="|".join(ids[start : start + 50]),
                props="claims",
            ).json()
            for key, entity in answer.get("entities", {}).items():
                claim = entity.get("claims", {}).get("P18")
                if claim:
                    found[key] = claim[0]["mainsnak"]["datavalue"]["value"]
        return found

    def handle(self, *args, **options):
        time.sleep(1)
        elements = http_client.request(
            "POST", settings.OVERPASS_URL, data={"data": QUERY}, timeout=240
        ).json()["elements"]
        catalog = {p["id"] for p in repository.current_places()}
        tags = {f"osm:{e['type']}/{e['id']}": e["tags"] for e in elements}
        tags = {key: value for key, value in tags.items() if key in catalog}
        files = {key: photos.commons_file(value) for key, value in tags.items()}
        missing = {
            k: tags[k]["wikidata"] for k, f in files.items() if not f and "wikidata" in tags[k]
        }
        by_entity = self.wikidata_images(sorted(set(missing.values()))) if missing else {}
        files.update({key: by_entity.get(entity) for key, entity in missing.items()})
        found = {}
        for key, name in sorted((k, f) for k, f in files.items() if f):
            try:
                photo = photo_of(name, WIDTH)
            except (ApiError, KeyError, ValueError) as error:
                self.stdout.write(f"{key}: falló ({error})")
                continue
            if photo:
                found[key] = {"url": photo.pop("download"), **photo}
        snapshot = {"as_of": timezone.localdate().isoformat(), "photos": found}
        photos.PATH.write_text(
            json.dumps(snapshot, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n"
        )
        photos.load.cache_clear()
        self.stdout.write(f"{len(found)} fotos libres para {len(tags)} lugares con referencia")
