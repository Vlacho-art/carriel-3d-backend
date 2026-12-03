"""Genera culture_seed.json y gastronomy.json con textos reales de Wikipedia."""

import json
import re
import time
from dataclasses import asdict

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.culture.models import Dish
from apps.culture.services import wikipedia
from apps.geodata.services import boundaries

PAUSE_SECONDS = 2
WAITS = (30, 60, 120, 240)
GASTRONOMY_ARTICLE = "Gastronomía paisa"
# Un plato entra solo si el artículo de gastronomía regional lo menciona.
DISHES = {
    "bandeja-paisa": ("Bandeja paisa", "bandeja paisa"),
    "arepa": ("Arepa", "arepa"),
    "sancocho": ("Sancocho", "sancocho"),
    "mazamorra": ("Mazamorra", "mazamorra"),
    "empanada": ("Empanada", "empanada"),
    "morcilla": ("Morcilla", "morcilla"),
    "chicharron": ("Chicharrón", "chicharr"),
    "aguapanela": ("Aguapanela", "aguapanela"),
}
# El nombre en OSM difiere del título del artículo.
TITLE_OVERRIDES = {"san-pedro-de-los-milagros": "San Pedro de los Milagros"}
SUBREGION_ARTICLES = {
    "bajo-cauca": "Bajo Cauca antioqueño",
    "magdalena-medio": "Magdalena Medio antioqueño",
    "nordeste": "Nordeste antioqueño",
    "norte": "Norte antioqueño",
    "occidente": "Occidente antioqueño",
    "oriente": "Oriente antioqueño",
    "suroeste": "Suroeste antioqueño",
    "uraba": "Urabá antioqueño",
    "valle-de-aburra": "Valle de Aburrá",
}


def get_json(url, params=None):
    """JSON de Wikipedia, None si no existe; espera cuando limita las consultas."""
    headers = {"User-Agent": settings.HTTP_USER_AGENT}
    for wait in (*WAITS, None):
        time.sleep(PAUSE_SECONDS)
        response = requests.get(url, params=params, headers=headers, timeout=30)
        if response.status_code == 404:
            return None
        if response.ok:
            return response.json()
        if wait is None:
            raise CommandError(f"Wikipedia respondió {response.status_code}: {url}")
        time.sleep(wait)


def entry_from(data, own_article):
    return {
        "title": data["title"],
        "extract": data["extract"],
        "source_url": data["content_urls"]["desktop"]["page"],
        "license": wikipedia.LICENSE,
        "own_article": own_article,
    }


def municipality_article(municipality_id, name):
    override = TITLE_OVERRIDES.get(municipality_id)
    for title in (override,) if override else (f"{name} (Antioquia)", name):
        data = get_json(wikipedia.summary_url(title))
        if not data or data["type"] != "standard":
            continue
        text = f"{data['title']} {data['extract']}"
        if "Antioquia" in text and re.search(r"municipio|distrito|ciudad", text, re.I):
            return entry_from(data, True)
    return None


def regional_text():
    data = get_json(
        "https://es.wikipedia.org/w/api.php",
        {
            "action": "query",
            "prop": "extracts",
            "explaintext": 1,
            "format": "json",
            "titles": GASTRONOMY_ARTICLE,
            "redirects": 1,
        },
    )
    return next(iter(data["query"]["pages"].values()))["extract"].casefold()


class Command(BaseCommand):
    help = "Genera las semillas de cultura y gastronomía"

    def save(self, name, payload):
        path = wikipedia.SEED_DIR / name
        text = json.dumps(payload, ensure_ascii=False, indent=1) + "\n"
        path.write_text(text, encoding="utf-8", newline="\n")

    def handle(self, *args, **options):
        as_of = timezone.localdate().isoformat()
        self.build_dishes(as_of)
        regions = {}
        for key, title in SUBREGION_ARTICLES.items():
            data = get_json(wikipedia.summary_url(title))
            if data and data["type"] == "standard":
                regions[key] = entry_from(data, False)
        department = entry_from(get_json(wikipedia.summary_url("Antioquia")), False)
        notes = {}
        for item in boundaries.list_municipalities():
            found = municipality_article(item["id"], item["name"])
            notes[item["id"]] = found or regions.get(item["subregion_id"], department)
            self.stdout.write(f"{item['id']}: {notes[item['id']]['title']}")
            self.stdout.flush()
        self.save("culture_seed.json", {"as_of": as_of, "notes": notes})
        own = sum(note["own_article"] for note in notes.values())
        self.stdout.write(f"{len(notes)} municipios, {own} con artículo propio")

    def build_dishes(self, as_of):
        article = regional_text()
        dishes = []
        for key, (title, word) in DISHES.items():
            data = get_json(wikipedia.summary_url(title)) if word in article else None
            if not data or data["type"] != "standard":
                self.stdout.write(f"Plato omitido: {title}")
                continue
            dish = Dish(
                id=key,
                name=title,
                description=data["extract"],
                source=data["content_urls"]["desktop"]["page"],
                license=wikipedia.LICENSE,
            )
            dishes.append(asdict(dish))
        source = wikipedia.summary_url(GASTRONOMY_ARTICLE)
        self.save("gastronomy.json", {"as_of": as_of, "selected_from": source, "dishes": dishes})
        self.stdout.write(f"{len(dishes)} platos: " + ", ".join(d["name"] for d in dishes))
