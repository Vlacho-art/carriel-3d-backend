from django.urls import path

from apps.geodata import views

urlpatterns = [
    path("boundaries/", views.boundaries, name="boundaries"),
    path("municipalities/", views.municipalities, name="municipalities"),
]
