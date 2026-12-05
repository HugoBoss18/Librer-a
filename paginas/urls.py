# paginas/urls.py
from django.urls import path

from .views import VistaInicio, VistaAcercaDe  # nuevo

urlpatterns = [
    path("acerca-de/", VistaAcercaDe.as_view(), name="acerca_de"),  # nuevo
    path("", VistaInicio.as_view(), name="inicio"),
]