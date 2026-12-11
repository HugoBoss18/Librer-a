# libros/tests.py
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils.http import urlencode

from .models import Libro, Resena


class PruebasLibros(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lectora = get_user_model().objects.create_user(
            username="lectora", email="lectora@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.libro = Libro.objects.create(
            titulo="Pedro Páramo", autor="Juan Rulfo", precio="189.00"
        )
        cls.resena = Resena.objects.create(
            libro=cls.libro,
            autor=cls.lectora,
            calificacion=5,
            comentario="Una obra maestra.",
        )

    def test_libro(self):
        self.assertEqual(str(self.libro), "Pedro Páramo")
        self.assertEqual(self.libro.autor, "Juan Rulfo")
        self.assertEqual(str(self.libro.precio), "189.00")
        self.assertEqual(self.libro.calificacion_promedio(), 5)

    def test_lista_libros(self):
        respuesta = self.client.get(reverse("lista_libros"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Pedro Páramo")
        self.assertContains(respuesta, "5.0 / 5")
        self.assertTemplateUsed(respuesta, "libros/lista_libros.html")

    def test_detalle_libro(self):
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Juan Rulfo")
        self.assertContains(respuesta, "Una obra maestra.")
        self.assertContains(respuesta, "Inicia sesión")
        self.assertTemplateUsed(respuesta, "libros/detalle_libro.html")

    def test_libro_inexistente(self):
        respuesta = self.client.get("/libros/12345678-1234-1234-1234-123456789012/")
        self.assertEqual(respuesta.status_code, 404)


class PruebasResenas(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lector = get_user_model().objects.create_user(
            username="lector", email="lector@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.libro = Libro.objects.create(titulo="Aura", autor="Carlos Fuentes", precio="159.00")
        cls.url = reverse("nueva_resena", args=[cls.libro.pk])
        cls.datos = {"calificacion": "4", "comentario": "Breve y extraña."}

    def test_sin_sesion_redirige_al_login(self):
        respuesta = self.client.post(self.url, self.datos)
        url_login = f"{reverse('account_login')}?{urlencode({'next': self.url})}"
        self.assertRedirects(respuesta, url_login)
        self.assertEqual(Resena.objects.count(), 0)

    def test_publicar_resena(self):
        self.client.force_login(self.lector)
        respuesta = self.client.post(self.url, self.datos)
        self.assertRedirects(respuesta, self.libro.get_absolute_url())
        resena = Resena.objects.get()
        self.assertEqual(resena.autor, self.lector)
        self.assertEqual(resena.libro, self.libro)
        self.assertEqual(resena.calificacion, 4)

    def test_solo_una_resena_por_lector(self):
        self.client.force_login(self.lector)
        self.client.post(self.url, self.datos)
        respuesta = self.client.post(self.url, self.datos)
        self.assertContains(respuesta, "Ya escribiste una reseña de este libro.")
        self.assertEqual(Resena.objects.count(), 1)

    def test_get_no_permitido(self):
        self.client.force_login(self.lector)
        respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 405)

    def test_editar_resena(self):
        self.client.force_login(self.lector)
        resena = Resena.objects.create(
            libro=self.libro,
            autor=self.lector,
            calificacion=3,
            comentario="Primera versión.",
        )
        url = reverse("editar_resena", args=[self.libro.pk, resena.pk])
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta, url)
        respuesta = self.client.get(url)
        self.assertContains(respuesta, "Guardar cambios")
        respuesta = self.client.post(
            url, {"calificacion": "5", "comentario": "Versión corregida."}
        )
        self.assertRedirects(respuesta, self.libro.get_absolute_url())
        self.assertEqual(Resena.objects.get().comentario, "Versión corregida.")

    def test_otro_lector_no_puede_editar_resena(self):
        resena = Resena.objects.create(
            libro=self.libro,
            autor=self.lector,
            calificacion=3,
            comentario="Otra reseña.",
        )
        otro_lector = get_user_model().objects.create_user(
            username="otro", email="otro@ejemplo.mx", password="Clave-segura-2026"
        )
        self.client.force_login(otro_lector)
        url = reverse("editar_resena", args=[self.libro.pk, resena.pk])
        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 403)

    def test_integridad_unica_resena_por_lector_y_libro(self):
        libro = Libro.objects.create(
            titulo="La región más transparente",
            autor="Carlos Fuentes",
            precio="199.00",
        )
        Resena.objects.create(
            libro=libro,
            autor=self.lector,
            calificacion=4,
            comentario="Primera reseña.",
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Resena.objects.create(
                    libro=libro,
                    autor=self.lector,
                    calificacion=5,
                    comentario="Segunda reseña.",
                )