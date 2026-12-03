from django.urls import path

from apps.recommender import views

urlpatterns = [
    path("recommendations/", views.recommendations),
    path("budget/estimate/", views.budget_estimate),
    path("budget/lodging-options/", views.lodging_options),
    path("places/<path:place_id>/similar/", views.similar),
]
