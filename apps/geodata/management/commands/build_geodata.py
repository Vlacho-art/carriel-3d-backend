"""Genera data/processed/boundaries.geojson (PLAN §7-A)."""

import gzip
import json

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.geodata.services import boundaries

MAX_COMPRESSED_BYTES = 1_700_000  # PLAN D-16


class Command(BaseCommand):
    help = "Descarga los límites de Antioquia y guarda el snapshot."

    def handle(self, *args, **options):
        relations = boundaries.fetch_relations()
        as_of = timezone.localdate().isoformat()
        try:
            seed, excluded = boundaries.read_seed(), boundaries.read_excluded()
            collection = boundaries.build_collection(
                relations, seed, as_of, excluded, boundaries.read_overrides()
            )
            boundaries.validate(collection)
        except (KeyError, ValueError) as error:
            raise CommandError(f"Datos incompletos, no se guarda nada: {error}") from error
        content = json.dumps(collection, ensure_ascii=False, separators=(",", ":"))
        size = len(gzip.compress(content.encode()))
        if size > MAX_COMPRESSED_BYTES:
            raise CommandError(f"El archivo comprimido pesa {size} bytes; supera el límite.")
        boundaries.SNAPSHOT_PATH.write_text(content, encoding="utf-8", newline="\n")
        boundaries.load_snapshot.cache_clear()
        self.stdout.write(f"{len(relations)} relaciones leídas; {size} bytes comprimidos.")
