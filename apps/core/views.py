"""Vistas de infraestructura: salud, página de estado (Template) y 404 del API."""

from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from apps.core.middleware import error_response
from apps.core.models import ApiError


def health_payload():
    # data_date se completa cuando existan snapshots (Fase 2).
    return {"status": "ok", "version": settings.APP_VERSION, "data_date": None}


@require_GET
def health(request):
    return JsonResponse(health_payload())


@require_GET
def status_page(request):
    return render(request, "core/status.html", health_payload())


def api_not_found(request):
    return error_response(ApiError("not_found", "La ruta no existe.", 404))
