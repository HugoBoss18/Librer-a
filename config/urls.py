"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

# config/urls.py
from django.conf import settings  # nuevo
from django.conf.urls.static import static  # nuevo
from django.contrib import admin
from django.urls import path, include


urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),  # cambia
    path("", include("paginas.urls")),  # nuevo
    path("cuentas/", include("cuentas.urls")),
    path("cuentas/2fa/", include("allauth.mfa.urls")),
    path("cuentas/", include("allauth.urls")),  # nuevo
    path("libros/", include("libros.urls")),  # nuevo
    path("ordenes/", include("ordenes.urls")),  # nuevo
]  + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)  # nuevo

if "debug_toolbar" in settings.INSTALLED_APPS:  # nuevo
    from debug_toolbar.toolbar import debug_toolbar_urls  # nuevo

    urlpatterns += debug_toolbar_urls()  # nuevo