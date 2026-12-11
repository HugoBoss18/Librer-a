# cuentas/tests.py
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import resolve, reverse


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
