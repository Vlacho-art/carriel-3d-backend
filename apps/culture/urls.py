from django.urls import path

from apps.culture import views

urlpatterns = [
    path("municipalities/<slug:municipality_id>/culture/", views.culture),
]
