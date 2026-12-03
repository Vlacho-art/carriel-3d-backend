from django.urls import path

from apps.geodata import views

urlpatterns = [
    path("boundaries/", views.boundaries, name="boundaries"),
    path("terrain/", views.terrain, name="terrain"),
    path("municipalities/", views.municipalities, name="municipalities"),
    path("municipalities/<slug:municipality_id>/", views.municipality_detail),
    path("municipalities/<slug:municipality_id>/weather/", views.weather),
]
