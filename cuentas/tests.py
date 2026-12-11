# cuentas/tests.py
from urllib.parse import parse_qs, urlsplit

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import resolve, reverse
from allauth.socialaccount.models import SocialApp  # nuevo


SOCIALACCOUNT_PROVIDERS_TEST = {
    "discord": {"APPS": []},
    "github": {"APPS": []},
    "gitlab": {"APPS": []},
    "google": {
        **settings.SOCIALACCOUNT_PROVIDERS.get("google", {}),
        "APPS": [],
    },
}


class PruebasRegistro(TestCase):
    def setUp(self):
        url = reverse("account_signup")
        self.respuesta = self.client.get(url)

    def test_plantilla_registro(self):
        self.assertEqual(self.respuesta.status_code, 200)
        self.assertTemplateUsed(self.respuesta, "account/signup.html")
        self.assertTemplateUsed(self.respuesta, "_base.html")
        self.assertContains(self.respuesta, "Registrarse")
        self.assertNotContains(self.respuesta, "Hola, ¿estás perdido?")

    def test_formulario_registro(self):
        self.assertContains(self.respuesta, "csrfmiddlewaretoken")
        self.assertContains(self.respuesta, "form-control")
        self.assertContains(self.respuesta, 'name="email"')
        self.assertNotContains(self.respuesta, 'name="username"')

    def test_url_registro(self):
        vista = resolve("/cuentas/signup/")
        self.assertEqual(vista.url_name, "account_signup")

    def test_registro_crea_usuario(self):
        respuesta = self.client.post(
            reverse("account_signup"),
            {
                "email": "lectora@ejemplo.mx",
                "password1": "Clave-segura-2026",
                "password2": "Clave-segura-2026",
            },
        )
        self.assertRedirects(respuesta, reverse("inicio"))
        usuario = get_user_model().objects.get(email="lectora@ejemplo.mx")
        self.assertEqual(usuario.username, "lectora")


class PruebasIngreso(TestCase):
    def setUp(self):
        get_user_model().objects.create_user(
            username="ana",
            email="ana@ejemplo.mx",
            password="Clave-segura-2026",
        )

    def test_ingreso_con_email(self):
        respuesta = self.client.post(
            reverse("account_login"),
            {"login": "ana@ejemplo.mx", "password": "Clave-segura-2026"},
            follow=True,
        )
        self.assertRedirects(respuesta, reverse("inicio"))
        self.assertContains(respuesta, 'class="alert alert-success')
        self.assertContains(respuesta, "ana@ejemplo.mx")

    def test_ingreso_con_usuario_no_funciona(self):
        respuesta = self.client.post(
            reverse("account_login"),
            {"login": "ana", "password": "Clave-segura-2026"},
        )
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(respuesta.wsgi_request.user.is_authenticated)


class PruebasSesion(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_user(
            username="usuario",
            email="usuario@ejemplo.mx",
            password="Clave-segura-2026",
        )

    def test_plantilla_inicio_sesion(self):
        respuesta = self.client.get(reverse("account_login"))
        self.assertTemplateUsed(respuesta, "account/login.html")
        self.assertTemplateUsed(respuesta, "_base.html")

    def test_inicio_sesion_redirige_a_inicio(self):
        respuesta = self.client.post(
            reverse("account_login"),
            {"login": self.usuario.email, "password": "Clave-segura-2026"},
            follow=True,
        )
        self.assertRedirects(respuesta, reverse("inicio"))

    def test_cierre_sesion_muestra_confirmacion_y_cancelar(self):
        self.client.force_login(self.usuario)
        respuesta = self.client.get(reverse("account_logout"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, "account/logout.html")
        self.assertTemplateUsed(respuesta, "_base.html")
        self.assertContains(respuesta, "Sí, cerrar sesión")
        self.assertContains(respuesta, "Cancelar")

    def test_cierre_sesion_por_post_redirige_y_desautentica(self):
        self.client.force_login(self.usuario)
        respuesta = self.client.post(reverse("account_logout"))
        self.assertRedirects(respuesta, reverse("inicio"))
        self.assertFalse(respuesta.wsgi_request.user.is_authenticated)

    def test_cambio_contrasena_usa_diseno_de_libreria(self):
        self.client.force_login(self.usuario)
        respuesta = self.client.get(reverse("account_change_password"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, "allauth/layouts/base.html")
        self.assertTemplateUsed(respuesta, "_base.html")
        self.assertContains(respuesta, "Cambiar contraseña")
        self.assertContains(respuesta, "bootstrap")

    def test_inicio_saluda_a_usuario_autenticado(self):
        self.client.force_login(self.usuario)
        respuesta = self.client.get(reverse("inicio"))
        self.assertContains(respuesta, f"Hola, {self.usuario.email}")

    def test_inicio_no_saluda_a_usuario_anonimo(self):
        respuesta = self.client.get(reverse("inicio"))
        self.assertNotContains(respuesta, "Hola")


class PruebasUsuarioPersonalizado(TestCase):
    def test_crear_usuario(self):
        Usuario = get_user_model()
        usuario = Usuario.objects.create_user(
            username="ana",
            email="ana@ejemplo.mx",
            password="Clave-segura-2026",
        )
        self.assertEqual(usuario.username, "ana")
        self.assertEqual(usuario.email, "ana@ejemplo.mx")
        self.assertIsNone(usuario.fecha_nacimiento)
        self.assertTrue(usuario.is_active)
        self.assertFalse(usuario.is_staff)
        self.assertFalse(usuario.is_superuser)

    def test_crear_superusuario(self):
        Usuario = get_user_model()
        admin = Usuario.objects.create_superuser(
            username="jefa",
            email="jefa@ejemplo.mx",
            password="Clave-segura-2026",
        )
        self.assertEqual(admin.username, "jefa")
        self.assertEqual(admin.email, "jefa@ejemplo.mx")
        self.assertTrue(admin.is_active)
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)

@override_settings(
    SOCIALACCOUNT_PROVIDERS=SOCIALACCOUNT_PROVIDERS_TEST
)
class PruebasRedesSociales(TestCase):
    proveedores = ["discord", "github", "gitlab", "google"]

    def test_sin_aplicaciones_no_hay_botones(self):
        respuesta = self.client.get(reverse("account_login"))
        self.assertNotContains(respuesta, "Continuar con")

    def test_botones_de_proveedores(self):
        for proveedor in self.proveedores:
            SocialApp.objects.create(
                provider=proveedor,
                name=proveedor,
                client_id="id-de-prueba",
                secret="secreto-de-prueba",
            )
        respuesta = self.client.get(reverse("account_login"))
        for nombre in ["Discord", "GitHub", "GitLab", "Google"]:
            self.assertContains(respuesta, f"Continuar con {nombre}")
        for proveedor in self.proveedores:
            self.assertContains(
                respuesta,
                f'/estaticos/img/proveedores/{proveedor}.svg',
            )

    def test_github_redirige_al_proveedor(self):
        SocialApp.objects.create(
            provider="github",
            name="GitHub",
            client_id="id-de-prueba",
            secret="secreto-de-prueba",
        )
        respuesta = self.client.post(reverse("github_login"))
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(
            respuesta["Location"].startswith("https://github.com/login/oauth/authorize")
        )
        self.assertIn("client_id=id-de-prueba", respuesta["Location"])
        self.assertIn("github%2Flogin%2Fcallback", respuesta["Location"])

    def test_google_pide_seleccionar_cuenta(self):
        google_settings = dict(SOCIALACCOUNT_PROVIDERS_TEST["google"])
        google_settings["APPS"] = [
            {
                "client_id": "id-de-prueba",
                "secret": "secreto-de-prueba",
                "key": "",
            }
        ]
        with self.settings(
            SOCIALACCOUNT_PROVIDERS={
                **SOCIALACCOUNT_PROVIDERS_TEST,
                "google": google_settings,
            }
        ):
            respuesta = self.client.post(reverse("google_login"))
        self.assertEqual(respuesta.status_code, 302)
        parametros = parse_qs(urlsplit(respuesta["Location"]).query)
        self.assertEqual(parametros["prompt"], ["select_account"])

    def test_cuentas_conectadas_desde_menu(self):
        SocialApp.objects.create(
            provider="github",
            name="GitHub",
            client_id="id-de-prueba",
            secret="secreto-de-prueba",
        )
        usuario = get_user_model().objects.create_user(
            username="lectora",
            email="lectora@ejemplo.mx",
            password="Clave-segura-2026",
        )
        self.client.force_login(usuario)
        respuesta_inicio = self.client.get(reverse("inicio"))
        self.assertContains(respuesta_inicio, "Cuentas conectadas")
        self.assertContains(
            respuesta_inicio,
            f'href="{reverse("socialaccount_connections")}"',
        )

        respuesta_conexiones = self.client.get(reverse("socialaccount_connections"))
        self.assertEqual(respuesta_conexiones.status_code, 200)
        self.assertTemplateUsed(respuesta_conexiones, "_base.html")
        self.assertContains(
            respuesta_conexiones,
            "/estaticos/img/proveedores/github.svg",
        )
        self.assertContains(
            respuesta_conexiones,
            'href="/cuentas/github/login/?process=connect"',
        )