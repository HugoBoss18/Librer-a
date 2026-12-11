# libros/urls.py
from django.urls import path

from .views import (
    VistaDetalleLibro,
    VistaEditarResena,
    VistaEditarLibro,
    VistaListaLibros,
    VistaNuevaResena,
    VistaNuevoLibro,  # nuevo
)

urlpatterns = [
    path("", VistaListaLibros.as_view(), name="lista_libros"),
    path("<uuid:pk>/", VistaDetalleLibro.as_view(), name="detalle_libro"),
    path("<uuid:pk>/resena/", VistaNuevaResena.as_view(), name="nueva_resena"),
    path("nuevo/", VistaNuevoLibro.as_view(), name="nuevo_libro"),  # nuevo
    path("<uuid:pk>/editar/", VistaEditarLibro.as_view(), name="editar_libro"),
    path(
        "<uuid:pk>/resena/<int:resena_pk>/editar/",
        VistaEditarResena.as_view(),
        name="editar_resena",
    ),
]