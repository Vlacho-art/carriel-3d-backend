"""Cliente HTTP para las APIs externas: tiempo límite, reintentos y User-Agent (P3)."""

import time

import requests
from django.conf import settings

from apps.core.models import ApiError

RETRY_STATUSES = {429, 500, 502, 503, 504}


def request(method, url, **kwargs):
    """Devuelve la respuesta 2xx o lanza ApiError para que el servicio use su respaldo."""
    headers = {"User-Agent": settings.HTTP_USER_AGENT, **kwargs.pop("headers", {})}
    kwargs.setdefault("timeout", settings.HTTP_TIMEOUT_SECONDS)
    retries = kwargs.pop("retries", settings.HTTP_RETRIES)
    for attempt in range(retries + 1):
        try:
            response = requests.request(method, url, headers=headers, **kwargs)
        except requests.RequestException:
            response = None
        if response is not None:
            if response.ok:
                return response
            if response.status_code not in RETRY_STATUSES:
                break
        if attempt < retries:
            time.sleep(2**attempt)
    raise ApiError("upstream_unavailable", "El servicio externo no está disponible.", 502)
