# cuentas/tests.py
import re
from urllib.parse import parse_qs, urlsplit

from allauth.account.models import EmailAddress  # nuevo
from allauth.mfa.models import Authenticator
from allauth.mfa.totp.internal.auth import (
    TOTP,
    format_hotp_value,
    generate_totp_secret,
    hotp_value,
    yield_hotp_counters_from_time,
)
from allauth.socialaccount.models import SocialApp
from django.conf import settings  # nuevo
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import PBKDF2PasswordHasher
from django.core import mail  # nuevo
from django.core.cache import cache  # nuevo
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import resolve, reverse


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
        self.assertRedirects(respuesta, reverse("account_email_verification_sent"))  # nuevo
        self.assertFalse(respuesta.wsgi_request.user.is_authenticated)  # nuevo
        usuario = get_user_model().objects.get(email="lectora@ejemplo.mx")
        self.assertEqual(usuario.username, "lectora")
        self.assertEqual(len(mail.outbox), 1)  # nuevo
        self.assertEqual(  # nuevo
            mail.outbox[0].subject, "[Librería] Confirma tu correo electrónico"
        )
        self.assertEqual(mail.outbox[0].from_email, settings.DEFAULT_FROM_EMAIL)  # nuevo


class PruebasIngreso(TestCase):
    def setUp(self):
        cache.clear()  # nuevo
        usuario = get_user_model().objects.create_user(
            username="ana",
            email="ana@ejemplo.mx",
            password="Clave-segura-2026",
        )
        EmailAddress.objects.create(
            user=usuario,
            email=usuario.email,
            verified=True,
            primary=True,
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

    def test_ingreso_sin_confirmar_no_entra(self):  # nuevo
        EmailAddress.objects.filter(email="ana@ejemplo.mx").update(verified=False)
        respuesta = self.client.post(
            reverse("account_login"),
            {"login": "ana@ejemplo.mx", "password": "Clave-segura-2026"},
        )
        self.assertRedirects(respuesta, reverse("account_email_verification_sent"))
        self.assertFalse(respuesta.wsgi_request.user.is_authenticated)

    def test_hash_pbkdf2_se_actualiza_a_argon2_al_ingresar(self):
        usuario = get_user_model().objects.get(email="ana@ejemplo.mx")
        usuario.password = PBKDF2PasswordHasher().encode(
            "Clave-segura-2026", salt="sal-pbkdf2-anterior"
        )
        usuario.save(update_fields=["password"])

        respuesta = self.client.post(
            reverse("account_login"),
            {"login": usuario.email, "password": "Clave-segura-2026"},
        )

        self.assertRedirects(respuesta, reverse("inicio"))
        usuario.refresh_from_db()
        self.assertTrue(usuario.password.startswith("argon2$"))
        self.assertTrue(usuario.check_password("Clave-segura-2026"))

    def test_bloqueo_tras_cinco_intentos_fallidos(self):  # nuevo
        url = reverse("account_login")
        for _ in range(5):
            self.client.post(url, {"login": "ana@ejemplo.mx", "password": "otra-clave"})
        respuesta = self.client.post(
            url, {"login": "ana@ejemplo.mx", "password": "Clave-segura-2026"}
        )
        self.assertContains(respuesta, "Demasiados intentos fallidos")
        self.assertFalse(respuesta.wsgi_request.user.is_authenticated)

class PruebasSesion(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.usuario = get_user_model().objects.create_user(
            username="usuario",
            email="usuario@ejemplo.mx",
            password="Clave-segura-2026",
        )
        EmailAddress.objects.create(
            user=cls.usuario,
            email=cls.usuario.email,
            verified=True,
            primary=True,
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


class PruebasMFA(TransactionTestCase):
    def setUp(self):
        cache.clear()
        self.staff = get_user_model().objects.create_user(
            username="staff-mfa",
            email="staff-mfa@ejemplo.mx",
            password="Clave-segura-2026",
            is_staff=True,
        )
        EmailAddress.objects.create(
            user=self.staff,
            email=self.staff.email,
            verified=True,
            primary=True,
        )

    def codigo_totp(self, secreto):
        contador = next(yield_hotp_counters_from_time())
        return format_hotp_value(hotp_value(secreto, contador))

    def test_personal_sin_totp_debe_enrolarse_antes_de_entrar_al_admin(self):
        respuesta = self.client.post(
            reverse("account_login"),
            {"login": self.staff.email, "password": "Clave-segura-2026"},
            follow=True,
        )

        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(
            respuesta.resolver_match.url_name, "account_reauthenticate"
        )
        respuesta = self.client.post(
            reverse("account_reauthenticate"),
            {"password": "Clave-segura-2026"},
            follow=True,
        )
        self.assertEqual(respuesta.resolver_match.url_name, "mfa_activate_totp")
        secreto = self.client.session["mfa.totp.secret"]
        respuesta = self.client.post(
            reverse("mfa_activate_totp"),
            {"code": self.codigo_totp(secreto)},
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertTrue(
            Authenticator.objects.filter(
                user=self.staff, type=Authenticator.Type.TOTP
            ).exists()
        )
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)

    def test_personal_con_totp_debe_validarlo_en_cada_inicio_de_sesion(self):
        secreto = generate_totp_secret()
        TOTP.activate(self.staff, secreto)

        self.client.force_login(self.staff)
        respuesta = self.client.get(reverse("admin:index"))
        self.assertIn(reverse("account_login"), respuesta["Location"])
        self.assertFalse(respuesta.wsgi_request.user.is_authenticated)

        respuesta = self.client.post(
            reverse("account_login"),
            {"login": self.staff.email, "password": "Clave-segura-2026"},
        )
        self.assertRedirects(
            respuesta,
            reverse("mfa_authenticate"),
            fetch_redirect_response=False,
        )

        respuesta = self.client.post(
            reverse("mfa_authenticate"),
            {"code": self.codigo_totp(secreto)},
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)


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

class PruebasCorreo(TestCase):
    def setUp(self):
        cache.clear()

    def enlace_del_correo(self):
        return re.search(r"http://testserver(\S+)", mail.outbox[-1].body).group(1)

    def test_confirmar_correo(self):
        self.client.post(
            reverse("account_signup"),
            {
                "email": "lectora@ejemplo.mx",
                "password1": "Clave-segura-2026",
                "password2": "Clave-segura-2026",
            },
        )
        enlace = self.enlace_del_correo()
        respuesta = self.client.get(enlace)
        self.assertContains(respuesta, "¿Confirmas que")
        respuesta = self.client.post(enlace)
        self.assertRedirects(respuesta, reverse("inicio"))
        self.assertTrue(respuesta.wsgi_request.user.is_authenticated)
        self.assertTrue(EmailAddress.objects.get(email="lectora@ejemplo.mx").verified)

    def test_enlace_invalido(self):
        respuesta = self.client.get(reverse("account_confirm_email", args=["xyz"]))
        self.assertContains(respuesta, "no es válido")

    def test_reiniciar_contrasena(self):
        usuario = get_user_model().objects.create_user(
            username="ana", email="ana@ejemplo.mx", password="Clave-vieja-2026"
        )
        EmailAddress.objects.create(
            user=usuario, email=usuario.email, verified=True, primary=True
        )
        respuesta = self.client.post(
            reverse("account_reset_password"),
            {"email": "ana@ejemplo.mx"},
        )
        self.assertRedirects(respuesta, reverse("account_reset_password_done"))
        self.assertEqual(mail.outbox[0].subject, "[Librería] Restablece tu contraseña")
        self.assertEqual(mail.outbox[0].alternatives[0][1], "text/html")
        self.assertIn("Restablecer mi contraseña", mail.outbox[0].alternatives[0][0])
        respuesta = self.client.get(self.enlace_del_correo(), follow=True)
        formulario = respuesta.redirect_chain[-1][0]
        respuesta = self.client.post(
            formulario,
            {
                "password1": "Clave-nueva-2026",
                "password2": "Clave-nueva-2026",
            },
        )
        self.assertRedirects(respuesta, reverse("account_reset_password_from_key_done"))
        usuario.refresh_from_db()
        self.assertTrue(usuario.check_password("Clave-nueva-2026"))

    def test_reset_done_indica_revisar_correo(self):
        respuesta = self.client.get(reverse("account_reset_password_done"))
        self.assertEqual(respuesta.status_code, 200)
        self.assertTemplateUsed(respuesta, "account/password_reset_done.html")
        self.assertContains(respuesta, "Revisa tu correo")

    def test_reinicio_para_correo_desconocido(self):
        respuesta = self.client.post(
            reverse("account_reset_password"),
            {"email": "desconocido@ejemplo.mx"},
        )
        self.assertRedirects(respuesta, reverse("account_reset_password_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].subject, "[Librería] Cuenta desconocida")