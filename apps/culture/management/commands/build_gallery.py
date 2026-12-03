"""Descarga las fotos libres de platos y categorías (RF-19, PLAN D-39).

Uso: python manage.py build_gallery <carpeta public/galeria> <archivo.json>
La lista de archivos de Commons, elegida a mano, está en data/seed/gallery.json.
"""

import io
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from PIL import Image

from apps.core.models import ApiError
from apps.culture.management.commands.build_emblematic import get
from apps.culture.management.commands.build_town_photos import licences

WIDTH = 720


class Command(BaseCommand):
    help = "Genera las fotos de platos y categorías."

    def add_arguments(self, parser):
        parser.add_argument("images", type=Path)
        parser.add_argument("data", type=Path)

    def handle(self, *args, **options):
        folder, output = options["images"], options["data"]
        folder.mkdir(parents=True, exist_ok=True)
        seed = settings.BASE_DIR / "data" / "seed" / "gallery.json"
        selection = json.loads(seed.read_text(encoding="utf-8"))
        free = licences(sorted({name for names in selection.values() for name in names}))
        gallery = {}
        for group, names in selection.items():
            for number, name in enumerate(names):
                if name not in free:
                    self.stdout.write(f"{group}: sin licencia libre o no encontrada: {name}")
                    continue
                photo = dict(free[name])
                url, path = photo.pop("download"), folder / f"{group}-{number}.webp"
                if not path.exists():
                    try:
                        picture = Image.open(io.BytesIO(get(url).content)).convert("RGB")
                        picture.thumbnail((WIDTH, WIDTH))
                        picture.save(path, "WEBP", quality=74)
                    except (ApiError, OSError) as error:
                        self.stdout.write(f"{group}: falló ({error})")
                        continue
                gallery.setdefault(group, []).append({"src": f"/galeria/{path.name}", **photo})
        output.write_text(json.dumps(gallery, ensure_ascii=False, indent=1) + "\n", "utf-8")
        self.stdout.write(f"{sum(map(len, gallery.values()))} fotos")
