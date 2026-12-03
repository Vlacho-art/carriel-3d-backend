"""Descarga una foto libre por municipio (RF-18, PLAN D-37).

Uso: python manage.py build_town_photos <carpeta public/municipios> <archivo.json>
Usa la imagen principal de Wikidata del artículo de cada municipio. Se puede repetir:
no vuelve a descargar lo que ya existe.
"""

import io
import json
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from PIL import Image

from apps.core.models import ApiError
from apps.culture.management.commands.build_emblematic import (
    COMMONS,
    FREE,
    author_of,
    clean,
    get,
)

WIKIPEDIA = "https://es.wikipedia.org/w/api.php"
WIKIDATA = "https://www.wikidata.org/w/api.php"
WIDTH = 960
BATCH = 50
REJECTED = {"narino"}  # revisada a ojo: no se distingue el lugar


def chunks(items):
    for start in range(0, len(items), BATCH):
        yield items[start : start + BATCH]


def entities(titles):
    """Título del artículo -> identificador de Wikidata."""
    found = {}
    for group in chunks(titles):
        query = get(
            WIKIPEDIA,
            action="query",
            format="json",
            prop="pageprops",
            ppprop="wikibase_item",
            redirects=1,
            titles="|".join(group),
        ).json()["query"]
        by_title = {
            p["title"]: p.get("pageprops", {}).get("wikibase_item") for p in query["pages"].values()
        }
        renamed = {
            r["from"]: r["to"] for k in ("normalized", "redirects") for r in query.get(k, [])
        }
        for title in group:
            target = renamed.get(title, title)
            found[title] = by_title.get(renamed.get(target, target))
    return found


def images(ids):
    """Identificador de Wikidata -> nombre del archivo (propiedad P18)."""
    found = {}
    for group in chunks(ids):
        answer = get(
            WIKIDATA, action="wbgetentities", format="json", props="claims", ids="|".join(group)
        ).json()
        for key, entity in answer["entities"].items():
            claim = entity.get("claims", {}).get("P18")
            if claim:
                found[key] = claim[0]["mainsnak"]["datavalue"]["value"]
    return found


def licences(files):
    """Archivo -> datos de la foto; solo licencias libres."""
    found = {}
    for group in chunks(files):
        query = get(
            COMMONS,
            action="query",
            format="json",
            titles="|".join(f"File:{name}" for name in group),
            prop="imageinfo",
            iiprop="url|extmetadata",
            iiurlwidth=WIDTH,
        ).json()["query"]
        renamed = {r["to"]: r["from"] for r in query.get("normalized", [])}
        for page in query["pages"].values():
            if "imageinfo" not in page:
                continue
            info = page["imageinfo"][0]
            meta = {k: v.get("value", "") for k, v in info["extmetadata"].items()}
            license_name = clean(meta.get("LicenseShortName"))
            if FREE.match(license_name):
                name = renamed.get(page["title"], page["title"]).split(":", 1)[1]
                found[name] = {
                    "download": info.get("thumburl") or info["url"],
                    "author": author_of(meta.get("Artist")),
                    "license": license_name,
                    "photo_url": info["descriptionurl"],
                }
    return found


class Command(BaseCommand):
    help = "Genera una foto libre por municipio."

    def add_arguments(self, parser):
        parser.add_argument("images", type=Path)
        parser.add_argument("data", type=Path)

    def handle(self, *args, **options):
        folder, output = options["images"], options["data"]
        folder.mkdir(parents=True, exist_ok=True)
        seed = settings.BASE_DIR / "data" / "seed" / "culture_seed.json"
        notes = json.loads(seed.read_text(encoding="utf-8"))["notes"]
        titles = {k: n["title"] for k, n in notes.items() if n.get("own_article", True)}
        items = entities(sorted(titles.values()))
        files = images(sorted({i for i in items.values() if i}))
        towns = {k: files[items[t]] for k, t in titles.items() if items.get(t) in files}
        free = licences(sorted(set(towns.values())))
        photos = {}
        for municipality, name in sorted(towns.items()):
            if name not in free or municipality in REJECTED:
                continue
            photo = dict(free[name])
            url, path = photo.pop("download"), folder / f"{municipality}.webp"
            if not path.exists():
                try:
                    picture = Image.open(io.BytesIO(get(url).content)).convert("RGB")
                    picture.thumbnail((WIDTH, WIDTH))
                    picture.save(path, "WEBP", quality=72)
                except (ApiError, OSError) as error:
                    self.stdout.write(f"{municipality}: falló ({error})")
                    continue
            photos[municipality] = photo
        output.parent.mkdir(parents=True, exist_ok=True)
        payload = {"as_of": date.today().isoformat(), "photos": photos}
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", "utf-8")
        self.stdout.write(f"{len(photos)} de {len(notes)} municipios con foto")
