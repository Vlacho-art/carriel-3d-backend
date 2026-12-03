from django.urls import path

from apps.places import views

urlpatterns = [
    path("places/", views.places, name="places"),
    path("places/<path:place_id>/", views.place_detail, name="place_detail"),
]
