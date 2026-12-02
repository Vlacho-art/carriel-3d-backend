"""Genera boundaries.geojson y terrain.json en data/processed/ (PLAN §7-A)."""

import gzip
import json

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.geodata.services import boundaries, terrain

MAX_BOUNDARIES_BYTES = 1_700_000  # comprimido, PLAN D-16
MAX_TERRAIN_BYTES = 300_000  # T07


def dump(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


class Command(BaseCommand):
    help = "Descarga los límites y el relieve de Antioquia y guarda los snapshots."

    def add_arguments(self, parser):
        parser.add_argument("--only", choices=["boundaries", "terrain"])

    def handle(self, *args, only=None, **options):
        as_of = timezone.localdate().isoformat()
        if only != "terrain":
            self.build_boundaries(as_of)
        if only != "boundaries":
            self.build_terrain(as_of)

    def build_boundaries(self, as_of):
        relations = boundaries.fetch_relations()
        try:
            seed, excluded = boundaries.read_seed(), boundaries.read_excluded()
            collection = boundaries.build_collection(
                relations, seed, as_of, excluded, boundaries.read_overrides()
            )
            boundaries.validate(collection)
        except (KeyError, ValueError) as error:
            raise CommandError(f"Datos incompletos, no se guarda nada: {error}") from error
        content = dump(collection)
        size = len(gzip.compress(content.encode()))
        if size > MAX_BOUNDARIES_BYTES:
            raise CommandError(f"Los límites pesan {size} bytes comprimidos; superan el límite.")
        boundaries.SNAPSHOT_PATH.write_text(content, encoding="utf-8", newline="\n")
        boundaries.load_snapshot.cache_clear()
        self.stdout.write(f"{len(relations)} relaciones leídas; {size} bytes comprimidos.")

    def build_terrain(self, as_of):
        bbox = terrain.department_bbox(boundaries.load_snapshot())
        snapshot = terrain.to_snapshot(terrain.build_grid(bbox), bbox, as_of)
        content = dump(snapshot)
        if len(content) > MAX_TERRAIN_BYTES:
            raise CommandError(f"El relieve pesa {len(content)} bytes; supera el límite.")
        terrain.SNAPSHOT_PATH.write_text(content, encoding="utf-8", newline="\n")
        terrain.load_snapshot.cache_clear()
        terrain.load_grid.cache_clear()
        self.stdout.write(
            f"Relieve de {snapshot['min_m']} a {snapshot['max_m']} m; {len(content)} bytes."
        )
