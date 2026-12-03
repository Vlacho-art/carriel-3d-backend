"""Entrena ML-01 con el snapshot de lugares y lo guarda en data/models/."""

import joblib
from django.core.management.base import BaseCommand

from apps.places.services import repository
from apps.recommender.ml import content_based


class Command(BaseCommand):
    help = "Entrena los modelos de recomendación"

    def handle(self, *args, **options):
        places = list(repository.current_places())
        model = content_based.train(places, repository.load_snapshot()["as_of"])
        content_based.MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(model, content_based.MODEL_PATH, compress=3)
        rows, terms = model["matrix"].shape
        size = content_based.MODEL_PATH.stat().st_size // 1024
        self.stdout.write(f"ML-01: {rows} lugares, {terms} términos, {size} KB ({model['as_of']})")
        top = content_based.by_interests(model, places, {"nature"}, limit=5)
        for item in top:
            self.stdout.write(f"  naturaleza: {item.similarity:.3f} {item.place_id} {item.reason}")
