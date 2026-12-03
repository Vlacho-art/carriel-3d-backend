"""Descarga fotos con licencia libre y textos de lugares emblemáticos (RF-16, PLAN D-32).

Uso: python manage.py build_emblematic <carpeta public/emblematicos del frontend> <archivo.json>
Las fotos quedan alojadas en nuestro sitio: el navegador no consulta a terceros (P2).
"""

import html
import io
import json
import re
import time
from datetime import date
from pathlib import Path
from urllib.parse import quote, unquote

from django.core.management.base import BaseCommand
from PIL import Image

from apps.core import http_client
from apps.core.models import ApiError

# (id, artículo de Wikipedia en español, municipio)
PLACES = (
    ("penol", "Peñón de Guatapé", "guatape"),
    ("guatape", "Guatapé", "guatape"),
    ("puente-occidente", "Puente de Occidente", "santa-fe-de-antioquia"),
    ("santa-fe", "Santa Fe de Antioquia", "santa-fe-de-antioquia"),
    ("jardin", "Jardín (Antioquia)", "jardin"),
    ("jerico", "Jericó (Antioquia)", "jerico"),
    ("plaza-botero", "Plaza Botero", "medellin"),
    ("arvi", "Parque Arví", "medellin"),
    ("rio-claro", "Reserva Natural Cañón del Río Claro", "san-luis"),
)
SUMMARY = "https://es.wikipedia.org/api/rest_v1/page/summary/"
COMMONS = "https://commons.wikimedia.org/w/api.php"
FREE = re.compile(r"^(CC BY(-SA)? ?[\d.]*.*|CC0.*|Public domain.*)$", re.IGNORECASE)
MAX_WIDTH = 1200
PAUSE = 3  # segundos entre consultas, para no saturar a Wikimedia


def get(url, **params):
    time.sleep(PAUSE)
    return http_client.request("GET", url, params=params or None, timeout=30)


def clean(value):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value or "")).split())


def author_of(value):
    """Commons a veces deduce el autor y lo explica en inglés: se deja solo el nombre."""
    name = clean(value)
    assumed = re.search(r"No machine-readable author provided\. (.+?)(~commonswiki)? assumed", name)
    if assumed:
        return f"{assumed.group(1)} (según Wikimedia Commons)"
    return name or "Autor no indicado"


def first_sentences(text, limit=220):
    kept = ""
    for sentence in re.split(r"(?<=\.) ", text):
        if kept and len(kept) + len(sentence) > limit:
            break
        kept = f"{kept} {sentence}".strip()
    return kept


def photo_of(file_name, width=MAX_WIDTH):
    """Datos de licencia en Commons, o None si la foto no es libre o no está allí."""
    answer = get(
        COMMONS,
        action="query",
        format="json",
        titles=f"File:{file_name}",
        prop="imageinfo",
        iiprop="url|extmetadata",
        iiurlwidth=width,
    ).json()
    page = next(iter(answer["query"]["pages"].values()))
    if "imageinfo" not in page:
        return None
    info = page["imageinfo"][0]
    meta = {key: value.get("value", "") for key, value in info["extmetadata"].items()}
    license_name = clean(meta.get("LicenseShortName"))
    if not FREE.match(license_name):
        return None
    return {
        "download": info.get("thumburl") or info["url"],
        "author": author_of(meta.get("Artist")),
        "license": license_name,
        "license_url": meta.get("LicenseUrl") or None,
        "photo_url": info["descriptionurl"],
    }


class Command(BaseCommand):
    help = "Genera las fotos y textos de los lugares emblemáticos."

    def add_arguments(self, parser):
        parser.add_argument("images", type=Path)
        parser.add_argument("data", type=Path)

    def handle(self, *args, images, data, **options):
        images.mkdir(parents=True, exist_ok=True)
        items = []
        for key, title, municipality in PLACES:
            try:
                summary = get(SUMMARY + quote(title.replace(" ", "_"), safe="")).json()
                source = summary.get("originalimage", {}).get("source", "")
                photo = (
                    photo_of(unquote(source.split("?")[0].rsplit("/", 1)[-1])) if source else None
                )
                if photo is None:
                    self.stdout.write(f"{key}: sin foto libre, se omite")
                    continue
                picture = Image.open(io.BytesIO(get(photo.pop("download")).content))
                picture = picture.convert("RGB")
                picture.thumbnail((MAX_WIDTH, MAX_WIDTH))
                picture.save(images / f"{key}.webp", "WEBP", quality=78)
            except (ApiError, OSError, KeyError, ValueError) as error:
                self.stdout.write(f"{key}: falló ({error}), se omite")
                continue
            items.append(
                {
                    "id": key,
                    "name": summary["title"],
                    "municipality_id": municipality,
                    "description": first_sentences(summary["extract"]),
                    "article_url": summary["content_urls"]["desktop"]["page"],
                    "image": f"/emblematicos/{key}.webp",
                    "width": picture.width,
                    "height": picture.height,
                    **photo,
                }
            )
            self.stdout.write(f"{key}: ok · {photo['license']} · {photo['author'][:40]}")
        data.parent.mkdir(parents=True, exist_ok=True)
        payload = {"as_of": date.today().isoformat(), "places": items}
        data.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", "utf-8")
        self.stdout.write(f"{len(items)} lugares")
