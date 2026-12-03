"""Rutas raíz: página de estado y API bajo /api/v1/."""

from django.urls import include, path, re_path

from apps.core import views

urlpatterns = [
    path("", views.status_page, name="status"),
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/", include("apps.geodata.urls")),
    path("api/v1/", include("apps.culture.urls")),
    # Antes que places: su ruta de detalle capturaría "/similar/".
    path("api/v1/", include("apps.recommender.urls")),
    path("api/v1/", include("apps.reviews.urls")),
    path("api/v1/", include("apps.places.urls")),
    re_path(r"^api/", views.api_not_found),
]
