from django.urls import path

from apps.places import views

urlpatterns = [
    path("featured/", views.featured_places, name="featured"),
    path("photos/<slug:key>/", views.photo, name="photo"),
    path("places/", views.places, name="places"),
    path("places/<path:place_id>/", views.place_detail, name="place_detail"),
]
