# libros/tests.py
import io
import os
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.http import urlencode
from PIL import Image

from .models import Libro, Resena


MEDIA_DE_PRUEBA = tempfile.mkdtemp()


def imagen_de_prueba(nombre="portada.jpg"):
    archivo = io.BytesIO()
    Image.new("RGB", (40, 60), "brown").save(archivo, "JPEG")
    return SimpleUploadedFile(nombre, archivo.getvalue(), content_type="image/jpeg")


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
        self.assertContains(respuesta, "sin-portada.svg")
        self.assertTemplateUsed(respuesta, "libros/lista_libros.html")

    def test_detalle_libro(self):
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "Juan Rulfo")
        self.assertContains(respuesta, "Una obra maestra.")
        self.assertContains(respuesta, "Inicia sesión")
        self.assertContains(respuesta, "sin-portada.svg")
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


@override_settings(MEDIA_ROOT=MEDIA_DE_PRUEBA)
class PruebasPortadas(TestCase):
    @classmethod
    def setUpTestData(cls):
        Usuario = get_user_model()
        cls.empleada = Usuario.objects.create_user(
            username="empleada",
            email="empleada@ejemplo.mx",
            password="Clave-segura-2026",
            is_staff=True,
        )
        cls.lector = Usuario.objects.create_user(
            username="lector",
            email="lector@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.url = reverse("nuevo_libro")
        cls.datos = {
            "titulo": "Balún Canán",
            "autor": "Rosario Castellanos",
            "precio": "199.00",
        }

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_DE_PRUEBA, ignore_errors=True)

    def test_solo_el_personal_agrega_libros(self):
        self.client.force_login(self.lector)
        respuesta = self.client.get(self.url)
        self.assertEqual(respuesta.status_code, 403)

    def test_agregar_libro_con_portada(self):
        self.client.force_login(self.empleada)
        respuesta = self.client.post(
            self.url, {**self.datos, "portada": imagen_de_prueba()}
        )
        libro = Libro.objects.get(titulo="Balún Canán")
        self.assertRedirects(respuesta, libro.get_absolute_url())
        self.assertTrue(libro.portada.name.startswith("portadas/"))
        respuesta = self.client.get(libro.get_absolute_url())
        self.assertContains(respuesta, libro.portada.url)

    def test_rechaza_archivo_que_no_es_imagen(self):
        self.client.force_login(self.empleada)
        falsa = SimpleUploadedFile(
            "falsa.jpg", b"esto no es una imagen", content_type="image/jpeg"
        )
        respuesta = self.client.post(self.url, {**self.datos, "portada": falsa})
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Libro.objects.exists())

    def test_rechaza_portada_muy_grande(self):
        self.client.force_login(self.empleada)
        archivo = io.BytesIO()
        ruido = Image.frombytes("RGB", (1000, 1000), os.urandom(1000 * 1000 * 3))
        ruido.save(archivo, "PNG")
        grande = SimpleUploadedFile(
            "grande.png", archivo.getvalue(), content_type="image/png"
        )
        respuesta = self.client.post(self.url, {**self.datos, "portada": grande})
        self.assertContains(respuesta, "La portada no puede pesar más de 2 MB.")

    def test_solo_el_personal_edita_libros(self):
        libro = Libro.objects.create(
            titulo="Balún Canán", autor="Rosario Castellanos", precio="199.00"
        )
        self.client.force_login(self.lector)
        respuesta = self.client.get(reverse("editar_libro", args=[libro.pk]))
        self.assertEqual(respuesta.status_code, 403)

    def test_editar_libro_conserva_el_archivo_de_portada_anterior(self):
        libro = Libro.objects.create(
            titulo="Balún Canán",
            autor="Rosario Castellanos",
            precio="199.00",
            portada=imagen_de_prueba("anterior.jpg"),
        )
        portada_anterior = libro.portada.path
        self.client.force_login(self.empleada)
        url = reverse("editar_libro", args=[libro.pk])
        respuesta = self.client.post(
            url,
            {
                **self.datos,
                "titulo": "Balún Canán, edición revisada",
                "portada": imagen_de_prueba("nueva.jpg"),
            },
        )
        self.assertRedirects(respuesta, libro.get_absolute_url())
        libro.refresh_from_db()
        self.assertEqual(libro.titulo, "Balún Canán, edición revisada")
        self.assertNotEqual(libro.portada.path, portada_anterior)
        self.assertTrue(os.path.exists(portada_anterior))

    def test_muestra_rechaza_otra_extension(self):
        self.client.force_login(self.empleada)
        archivo = SimpleUploadedFile(
            "capitulo.txt", b"contenido", content_type="text/plain"
        )
        respuesta = self.client.post(self.url, {**self.datos, "muestra": archivo})
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(Libro.objects.exists())

    def test_extension_pdf_no_verifica_el_contenido(self):
        self.client.force_login(self.empleada)
        archivo = SimpleUploadedFile(
            "capitulo.pdf", b"esto no es un PDF", content_type="application/pdf"
        )
        respuesta = self.client.post(self.url, {**self.datos, "muestra": archivo})
        libro = Libro.objects.get(titulo="Balún Canán")
        self.assertRedirects(respuesta, libro.get_absolute_url())
        self.assertEqual(libro.muestra.read(), b"esto no es un PDF")