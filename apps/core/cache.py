"""Caché en memoria con las vigencias de PROJECT_SPEC §15."""

from django.core.cache import cache

TTL_PLACES = TTL_BOUNDARIES = 24 * 60 * 60
TTL_CULTURE = 7 * 24 * 60 * 60
TTL_WEATHER = 60 * 60


def get_or_set(key, ttl, producer):
    """Devuelve el valor en caché o lo calcula; los errores no se guardan."""
    value = cache.get(key)
    if value is None:
        value = producer()
        cache.set(key, value, ttl)
    return value
