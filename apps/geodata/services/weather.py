"""Clima actual y de 7 días (API-03, CC BY 4.0), con caché de 1 h."""

from dataclasses import dataclass

from django.core.cache import cache
from django.utils import timezone

from apps.core import cache as core_cache
from apps.core import http_client
from apps.core.models import ApiError, DataStatus

URL = "https://api.open-meteo.com/v1/forecast"
ATTRIBUTION = "Datos del clima: Open-Meteo.com (CC BY 4.0)"
STALE_TTL = 24 * 60 * 60  # último dato bueno, por si la API falla (P3)


@dataclass
class Weather:
    municipality_id: str
    temp_c: float
    precip_prob: int | None
    forecast_7d: list
    fetched_at: str


def fetch(municipality):
    params = {
        "latitude": municipality["centroid"]["lat"],
        "longitude": municipality["centroid"]["lon"],
        "current": "temperature_2m",
        "daily": "temperature_2m_min,temperature_2m_max,precipitation_probability_max",
        "forecast_days": 7,
        "timezone": "America/Bogota",
    }
    try:
        data = http_client.request("GET", URL, params=params).json()
        daily = data["daily"]
        days = [
            {"date": date, "temp_min_c": low, "temp_max_c": high, "precip_prob": rain}
            for date, low, high, rain in zip(
                daily["time"],
                daily["temperature_2m_min"],
                daily["temperature_2m_max"],
                daily["precipitation_probability_max"],
                strict=True,
            )
        ]
        return Weather(
            municipality_id=municipality["id"],
            temp_c=data["current"]["temperature_2m"],
            precip_prob=days[0]["precip_prob"],
            forecast_7d=days,
            fetched_at=timezone.localtime().isoformat(timespec="minutes"),
        )
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise ApiError("upstream_unavailable", "El clima no está disponible.", 502) from error


def get_weather(municipality):
    """Devuelve (Weather, estado). Si la API falla, usa el último dato y lo marca."""
    key = f"weather:{municipality['id']}"
    stale_key = f"{key}:last"

    def produce():
        weather = fetch(municipality)
        cache.set(stale_key, weather, STALE_TTL)
        return weather

    try:
        return core_cache.get_or_set(key, core_cache.TTL_WEATHER, produce), DataStatus.LIVE
    except ApiError:
        last = cache.get(stale_key)
        if last is None:
            raise
        return last, DataStatus.SNAPSHOT
