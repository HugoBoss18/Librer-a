# cuentas/urls.py
from django.contrib.auth.views import LoginView
from django.urls import path

from .views import VistaCierreSesion, VistaRegistro

urlpatterns = [
    path("login/", LoginView.as_view(template_name="registration/login.html"), name="login"),
    path("logout/", VistaCierreSesion.as_view(), name="logout"),
    path("registro/", VistaRegistro.as_view(), name="registro"),
]