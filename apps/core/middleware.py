"""Límite de peticiones por IP y errores uniformes en el API."""

import logging
import time

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse

from apps.core.models import ApiError

logger = logging.getLogger(__name__)


def client_ip(request):
    # El proxy de Render añade la IP real al final; lo anterior lo puede falsificar el cliente.
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return forwarded.split(",")[-1].strip() or request.META.get("REMOTE_ADDR", "")


def error_response(error):
    return JsonResponse(error.to_dict(), status=error.status)


class ThrottleMiddleware:
    """Ventana fija de un minuto; protege el API de abusos (PLAN §12)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith("/api/"):
            key = f"throttle:{client_ip(request)}:{int(time.time() // 60)}"
            cache.add(key, 0, 60)
            if cache.incr(key) > settings.THROTTLE_REQUESTS_PER_MINUTE:
                error = ApiError("rate_limited", "Demasiadas peticiones. Espera un minuto.", 429)
                return error_response(error)
        return self.get_response(request)


class ApiErrorMiddleware:
    """Convierte las excepciones de las vistas en el formato de error del API."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if isinstance(exception, ApiError):
            return error_response(exception)
        if not request.path.startswith("/api/"):
            return None
        logger.exception("Error no controlado en %s", request.path)
        return error_response(ApiError("internal_error", "Ocurrió un error inesperado.", 500))
