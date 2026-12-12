# paginas/tests.py
from django.test import SimpleTestCase
from django.urls import reverse, resolve
from django.templatetags.static import static
from .views import VistaAcercaDe, VistaInicio  # nuevo
from unittest.mock import patch  # nuevo
from django.core import mail  # nuevo

from django.test import SimpleTestCase, TestCase, override_settings  # cambia

class PruebasPaginaInicio(SimpleTestCase):
    def test_url_existe_en_ubicacion_correcta(self):
        respuesta = self.client.get("/")
        self.assertEqual(respuesta.status_code, 200)

    def test_nombre_url_pagina_inicio(self):
        respuesta = self.client.get(reverse("inicio"))
        self.assertEqual(respuesta.status_code, 200)

    def test_plantilla_pagina_inicio(self):  # nuevo
        respuesta = self.client.get("/")
        self.assertTemplateUsed(respuesta, "inicio.html")
        self.assertTemplateUsed(respuesta, "_base.html")

    def test_contenido_pagina_inicio(self):  # nuevo
        respuesta = self.client.get("/")
        self.assertContains(respuesta, "Página de inicio")

    def test_contenido_incorrecto_pagina_inicio(self):  # nuevo
        respuesta = self.client.get("/")
        self.assertNotContains(respuesta, "Hola, ¿estás perdido?")

    def test_html_pagina_inicio(self):  # nuevo
        respuesta = self.client.get("/")
        self.assertContains(respuesta, "<h1>Página de inicio</h1>", html=True, count=1)
        self.assertContains(respuesta, "<title>Librería - Inicio</title>", html=True)
        self.assertContains(respuesta, '<span id="anio"></span>', html=True)
        self.assertNotContains(respuesta, static("paginas/css/acerca_de.css"))

    def test_url_resuelve_vista_inicio(self):  # nuevo
        vista = resolve("/")
        self.assertEqual(vista.func.view_class, VistaInicio)
        self.assertEqual(vista.url_name, "inicio")

class PruebasPaginaAcercaDe(SimpleTestCase):  # nuevo
    def setUp(self):
        url = reverse("acerca_de")
        self.respuesta = self.client.get(url)

    def test_url_existe_en_ubicacion_correcta(self):
        respuesta = self.client.get("/acerca-de/")
        self.assertEqual(respuesta.status_code, 200)

    def test_plantilla_acerca_de(self):
        self.assertTemplateUsed(self.respuesta, "acerca_de.html")
        self.assertContains(self.respuesta, "<h1>Acerca de</h1>", html=True)

    def test_url_resuelve_vista_acerca_de(self):
        vista = resolve("/acerca-de/")
        self.assertEqual(vista.func.view_class, VistaAcercaDe)

    def test_archivos_estaticos(self):
        self.assertContains(self.respuesta, "bootstrap.min.css")
        self.assertContains(self.respuesta, static("css/base.css"))
        self.assertContains(self.respuesta, static("img/favicon.svg"))
        self.assertContains(self.respuesta, static("js/base.js"))
        self.assertContains(self.respuesta, static("img/logo.svg"), count=2)
        self.assertContains(self.respuesta, static("paginas/css/acerca_de.css"))

@override_settings(ADMINS=[("Administración", "admin@ejemplo.mx")])  # nuevo
class PruebasErrores(TestCase):
    def test_pagina_404_propia(self):
        respuesta = self.client.get("/no-existe/")
        self.assertEqual(respuesta.status_code, 404)
        self.assertTemplateUsed(respuesta, "404.html")
        self.assertContains(respuesta, "No encontramos esa página", status_code=404)

    def test_error_500_muestra_pagina_y_avisa(self):
        self.client.raise_request_exception = False
        with patch.object(
            VistaInicio, "get_context_data", side_effect=RuntimeError("falla de prueba")
        ):
            respuesta = self.client.get(reverse("inicio"))
        self.assertContains(respuesta, "Algo salió mal", status_code=500)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("falla de prueba", mail.outbox[0].body)