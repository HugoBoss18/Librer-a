# libros/tests.py
import io
import os
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache  # nuevo
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils.http import urlencode
from PIL import Image

from allauth.mfa.totp.internal.auth import TOTP, generate_totp_secret
from cuentas.signals import STAFF_MFA_SESSION_KEY

from .models import Libro, Resena
from .views import VistaBusqueda


MEDIA_DE_PRUEBA = tempfile.mkdtemp()


def imagen_de_prueba(nombre="portada.jpg", size=(40, 60)):
    archivo = io.BytesIO()
    Image.new("RGB", size, "brown").save(archivo, "JPEG")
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
        )
        call_command("crear_grupos", stdout=io.StringIO())
        catalogo = Group.objects.get(name="Catálogo")
        cls.empleada.groups.add(catalogo)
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

    def test_sin_permiso_no_agrega_libros(self):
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
        self.assertTrue(libro.miniatura.name.startswith("portadas/miniaturas/"))
        with Image.open(libro.miniatura) as miniatura:
            self.assertLessEqual(miniatura.width, 40)
            self.assertLessEqual(miniatura.height, 60)
        respuesta = self.client.get(libro.get_absolute_url())
        self.assertContains(respuesta, libro.portada.url)

    def test_lista_usa_la_miniatura(self):
        libro = Libro.objects.create(
            titulo="Balún Canán",
            autor="Rosario Castellanos",
            precio="199.00",
            portada=imagen_de_prueba(size=(400, 600)),
        )
        respuesta = self.client.get(reverse("lista_libros"))
        self.assertContains(respuesta, libro.miniatura.url)
        self.assertNotContains(respuesta, libro.portada.url)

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


class PruebasPermisos(TestCase):
    @classmethod
    def setUpTestData(cls):
        Usuario = get_user_model()
        call_command("crear_grupos", stdout=io.StringIO())
        catalogo = Group.objects.get(name="Catálogo")
        moderacion = Group.objects.get(name="Moderación")
        cls.autora = Usuario.objects.create_user(
            username="autora",
            email="autora@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.otro = Usuario.objects.create_user(
            username="otro",
            email="otro@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.moderadora = Usuario.objects.create_user(
            username="moderadora",
            email="moderadora@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.moderadora.groups.add(moderacion)
        cls.catalogadora = Usuario.objects.create_user(
            username="catalogadora",
            email="catalogadora@ejemplo.mx",
            password="Clave-segura-2026",
        )
        cls.catalogadora.groups.add(catalogo)
        cls.libro = Libro.objects.create(
            titulo="Aura", autor="Carlos Fuentes", precio="159.00"
        )
        cls.resena = Resena.objects.create(
            libro=cls.libro,
            autor=cls.autora,
            calificacion=4,
            comentario="Breve y extraña.",
        )
        cls.url = reverse("eliminar_resena", args=[cls.resena.pk])

    def test_anonimo_va_al_login(self):
        url_nuevo_libro = reverse("nuevo_libro")
        respuesta = self.client.get(url_nuevo_libro)
        url_login = (
            f"{reverse('account_login')}?"
            f"{urlencode({'next': url_nuevo_libro})}"
        )
        self.assertRedirects(respuesta, url_login)

    def test_permiso_propio(self):
        self.assertTrue(self.moderadora.has_perm("libros.moderar_resenas"))
        self.assertFalse(self.otro.has_perm("libros.moderar_resenas"))

    def test_otro_lector_no_ve_ni_puede_eliminar(self):
        self.client.force_login(self.otro)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertNotContains(respuesta, self.url)
        url_editar = reverse("editar_resena", args=[self.libro.pk, self.resena.pk])
        self.assertNotContains(respuesta, url_editar)
        self.assertEqual(self.client.get(url_editar).status_code, 403)
        respuesta = self.client.post(self.url)
        self.assertEqual(respuesta.status_code, 403)
        self.assertTemplateUsed(respuesta, "403.html")
        self.assertTrue(Resena.objects.exists())

    def test_la_autora_elimina_su_resena(self):
        self.client.force_login(self.autora)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta, self.url)
        respuesta = self.client.post(self.url, follow=True)
        self.assertRedirects(respuesta, self.libro.get_absolute_url())
        self.assertContains(respuesta, "Se eliminó la reseña.")
        self.assertFalse(Resena.objects.exists())

    def test_la_moderadora_elimina_cualquier_resena(self):
        self.client.force_login(self.moderadora)
        respuesta = self.client.get(self.libro.get_absolute_url())
        url_editar = reverse("editar_resena", args=[self.libro.pk, self.resena.pk])
        self.assertNotContains(respuesta, url_editar)
        self.assertContains(respuesta, self.url)
        self.assertEqual(self.client.get(url_editar).status_code, 403)
        respuesta = self.client.get(self.url)
        self.assertContains(respuesta, "Breve y extraña.")
        self.client.post(self.url)
        self.assertFalse(Resena.objects.exists())

    def test_catalogo_puede_eliminar_libro_y_sus_resenas(self):
        self.client.force_login(self.catalogadora)
        url = reverse("eliminar_libro", args=[self.libro.pk])
        respuesta = self.client.get(url)
        self.assertContains(respuesta, "También se eliminarán sus reseñas.")
        respuesta = self.client.post(url, follow=True)
        self.assertRedirects(respuesta, reverse("lista_libros"))
        self.assertFalse(Libro.objects.filter(pk=self.libro.pk).exists())
        self.assertFalse(Resena.objects.filter(pk=self.resena.pk).exists())

    def test_otro_lector_no_puede_eliminar_libro(self):
        self.client.force_login(self.otro)
        url = reverse("eliminar_libro", args=[self.libro.pk])
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertNotContains(respuesta, url)
        self.assertNotContains(
            respuesta, reverse("editar_libro", args=[self.libro.pk])
        )
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertTrue(Libro.objects.filter(pk=self.libro.pk).exists())

    def test_boton_editar_libro_requiere_permiso_change(self):
        url_editar = reverse("editar_libro", args=[self.libro.pk])
        self.client.force_login(self.otro)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertNotContains(respuesta, url_editar)
        self.client.force_login(self.catalogadora)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta, url_editar)


class PruebasCrearGrupos(TestCase):
    def test_crea_grupos_con_permisos_de_forma_idempotente(self):
        call_command("crear_grupos", stdout=io.StringIO())
        call_command("crear_grupos", stdout=io.StringIO())

        catalogo = Group.objects.get(name="Catálogo")
        moderacion = Group.objects.get(name="Moderación")
        permisos_catalogo = set(
            catalogo.permissions.filter(content_type__app_label="libros").values_list(
                "codename", flat=True
            )
        )
        permisos_moderacion = set(
            moderacion.permissions.filter(
                content_type__app_label="libros"
            ).values_list("codename", flat=True)
        )
        self.assertTrue(
            {"add_libro", "change_libro", "delete_libro"} <= permisos_catalogo
        )
        self.assertIn("moderar_resenas", permisos_moderacion)
        self.assertEqual(
            Group.objects.filter(name__in=["Catálogo", "Moderación"]).count(), 2
        )

class PruebasBusqueda(TestCase):
    @classmethod
    def setUpTestData(cls):
        Libro.objects.create(titulo="Pedro Páramo", autor="Juan Rulfo", precio="189.00")
        Libro.objects.create(titulo="Aura", autor="Carlos Fuentes", precio="159.00")
        cls.lector = get_user_model().objects.create_user(
            username="lector-busqueda", email="busqueda@ejemplo.mx"
        )
        cls.url = reverse("busqueda")

    def buscar(self, consulta):
        return self.client.get(self.url, {"q": consulta})

    def test_por_titulo_sin_acentos_ni_mayusculas(self):
        respuesta = self.buscar("PARAMO")
        self.assertContains(respuesta, "Pedro Páramo")
        self.assertNotContains(respuesta, "Aura")

    def test_por_autor(self):
        respuesta = self.buscar("fuentes")
        self.assertContains(respuesta, "Aura")
        self.assertNotContains(respuesta, "Pedro Páramo")
        self.assertContains(respuesta, ">Buscar</button>")

    def test_busca_terminos_en_cualquier_orden(self):
        libro = Libro.objects.create(
            titulo="El laberinto de la soledad",
            autor="Octavio Paz",
            precio="200.00",
        )
        respuesta = self.buscar("soledad laberinto")
        self.assertContains(respuesta, libro.titulo)

    def test_busca_en_resenas_y_no_duplica_libros(self):
        libro = Libro.objects.get(titulo="Aura")
        Resena.objects.create(
            libro=libro,
            autor=self.lector,
            calificacion=4,
            comentario="Un laberinto de soledad.",
        )
        otro_lector = get_user_model().objects.create_user(
            username="otro-lector", email="otro@ejemplo.mx"
        )
        Resena.objects.create(
            libro=libro,
            autor=otro_lector,
            calificacion=2,
            comentario="Laberinto y soledad.",
        )
        tercera_lectora = get_user_model().objects.create_user(
            username="tercera-lectora", email="tercera@ejemplo.mx"
        )
        Resena.objects.create(
            libro=libro,
            autor=tercera_lectora,
            calificacion=1,
            comentario="Otra reseña.",
        )

        respuesta = self.buscar("laberinto soledad")

        self.assertContains(respuesta, "Aura")
        self.assertContains(respuesta, "2.3 / 5")
        self.assertEqual(len(respuesta.context["libros"]), 1)

    def test_busqueda_anota_el_promedio_en_una_consulta(self):
        libro = Libro.objects.get(titulo="Aura")
        Resena.objects.create(
            libro=libro,
            autor=self.lector,
            calificacion=4,
            comentario="Muy buena.",
        )
        vista = VistaBusqueda()
        vista.setup(RequestFactory().get(self.url, {"q": "fuentes"}))

        with self.assertNumQueries(1):
            resultado = vista.get_queryset().get(pk=libro.pk)

        self.assertEqual(resultado.promedio, 4)
        self.assertContains(self.buscar("fuentes"), "★ 4.0 / 5")

    def test_precio_maximo_sin_consulta(self):
        respuesta = self.client.get(self.url, {"q": "", "max": "160"})
        self.assertContains(respuesta, "Aura")
        self.assertNotContains(respuesta, "Pedro Páramo")
        self.assertEqual(len(respuesta.context["libros"]), 1)

    def test_precio_maximo_invalido_se_ignora(self):
        respuesta = self.client.get(self.url, {"q": "fuentes", "max": "no-es-numero"})
        self.assertContains(respuesta, "Aura")

    def test_paginacion_conserva_la_consulta(self):
        for numero in range(10):
            Libro.objects.create(
                titulo=f"Rulfo {numero}",
                autor="Otro autor",
                precio="100.00",
            )

        respuesta = self.buscar("rulfo")

        self.assertEqual(len(respuesta.context["libros"]), 10)
        self.assertContains(respuesta, "?q=rulfo&amp;page=2")
        segunda_pagina = self.client.get(self.url, {"q": "rulfo", "page": 2})
        self.assertEqual(segunda_pagina.status_code, 200)
        self.assertEqual(len(segunda_pagina.context["libros"]), 1)

    def test_sin_resultados(self):
        respuesta = self.buscar("Cervantes")
        self.assertContains(respuesta, "No encontramos libros con «Cervantes»")

    def test_consulta_vacia(self):
        respuesta = self.buscar("   ")
        self.assertContains(
            respuesta, "Busca por título, autor o reseñas, o indica un precio máximo."
        )
        self.assertEqual(len(respuesta.context["libros"]), 0)

    def test_la_consulta_se_escapa(self):
        respuesta = self.buscar("<b>hola</b>")
        self.assertContains(respuesta, "&lt;b&gt;hola&lt;/b&gt;")
        self.assertNotContains(respuesta, "<b>hola</b>")


class PruebasRendimiento(TestCase):  # nuevo
    @classmethod
    def setUpTestData(cls):
        cls.libro = Libro.objects.create(
            titulo="Pedro Páramo", autor="Juan Rulfo", precio="189.00"
        )
        for n in range(5):
            lector = get_user_model().objects.create_user(
                username=f"lector{n}",
                email=f"lector{n}@ejemplo.mx",
                password="Clave-segura-2026",
            )
            Resena.objects.create(
                libro=cls.libro, autor=lector, calificacion=4, comentario="Muy bueno."
            )

    def setUp(self):
        cache.clear()

    def test_detalle_con_consultas_fijas(self):
        with self.assertNumQueries(3):
            respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta, "lector4")

    def test_lista_con_promedio_en_dos_consultas(self):
        with self.assertNumQueries(2):
            respuesta = self.client.get(reverse("lista_libros"))
        self.assertContains(respuesta, "★ 4.0")

    def test_lista_usa_el_fragmento_cacheado_por_pagina(self):
        url = reverse("lista_libros")
        self.client.get(url)
        with self.assertNumQueries(1):
            respuesta = self.client.get(url)
        self.assertContains(respuesta, "Pedro Páramo")

    def test_libro_nuevo_invalida_la_cache_de_la_lista(self):
        self.client.get(reverse("lista_libros"))
        catalogadora = get_user_model().objects.create_superuser(
            username="catalogadora-cache",
            email="catalogadora-cache@ejemplo.mx",
            password="Clave-segura-2026",
        )
        self.client.force_login(catalogadora)
        TOTP.activate(catalogadora, generate_totp_secret())
        session = self.client.session
        session[STAFF_MFA_SESSION_KEY] = str(catalogadora.pk)
        session.save()
        respuesta = self.client.post(
            reverse("nuevo_libro"),
            {"titulo": "A nuevo libro", "autor": "Autora", "precio": "120.00"},
        )
        libro = Libro.objects.get(titulo="A nuevo libro")
        self.assertRedirects(respuesta, libro.get_absolute_url())
        self.assertContains(self.client.get(reverse("lista_libros")), "A nuevo libro")

    def test_resena_nueva_invalida_la_cache_de_la_lista(self):
        self.client.get(reverse("lista_libros"))
        lector = get_user_model().objects.create_user(
            username="nuevo-lector",
            email="nuevo-lector@ejemplo.mx",
            password="Clave-segura-2026",
        )
        self.client.force_login(lector)
        respuesta = self.client.post(
            reverse("nueva_resena", args=[self.libro.pk]),
            {"calificacion": "5", "comentario": "Excelente."},
        )
        self.assertRedirects(respuesta, self.libro.get_absolute_url())
        self.assertContains(self.client.get(reverse("lista_libros")), "★ 4.2")