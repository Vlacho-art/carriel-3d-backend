from django.urls import path

from apps.recommender import views

urlpatterns = [
    path("recommendations/", views.recommendations),
    path("places/<path:place_id>/similar/", views.similar),
]
