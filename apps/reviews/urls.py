from django.urls import path

from apps.reviews import views

urlpatterns = [path("places/<path:place_id>/reviews/", views.reviews)]
