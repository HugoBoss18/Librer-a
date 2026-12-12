# ordenes/tests.py
import hashlib
import hmac
import json
import time
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core import mail
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils.http import urlencode

from libros.models import Libro

from .admin import OrdenAdmin
from .models import Orden

SECRETO_DE_PRUEBA = "whsec_prueba"


def firmar(cuerpo, secreto=SECRETO_DE_PRUEBA):
    marca = int(time.time())
    firma = hmac.new(
        secreto.encode(), f"{marca}.{cuerpo}".encode(), hashlib.sha256
    ).hexdigest()
    return f"t={marca},v1={firma}"


@override_settings(
    STRIPE_SECRET_KEY="sk_test_prueba",
    STRIPE_WEBHOOK_SECRET=SECRETO_DE_PRUEBA,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class PruebasOrdenes(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.lectora = get_user_model().objects.create_user(
            username="lectora", email="lectora@ejemplo.mx", password="Clave-segura-2026"
        )
        cls.libro = Libro.objects.create(titulo="Aura", autor="Carlos Fuentes", precio="159.00")
        cls.url = reverse("comprar_libro", args=[cls.libro.pk])

    def test_comprar_requiere_sesion(self):
        respuesta = self.client.post(self.url)
        url_login = f"{reverse('account_login')}?{urlencode({'next': self.url})}"
        self.assertRedirects(respuesta, url_login)
        self.assertFalse(Orden.objects.exists())

    @patch("ordenes.views.cliente_stripe")
    def test_comprar_crea_orden_y_redirige_a_stripe(self, cliente_stripe):
        crear = cliente_stripe.return_value.v1.checkout.sessions.create
        crear.return_value = SimpleNamespace(
            id="cs_test_123", url="https://checkout.stripe.com/c/pay/cs_test_123"
        )
        self.client.force_login(self.lectora)
        respuesta = self.client.post(self.url)
        self.assertRedirects(
            respuesta, "https://checkout.stripe.com/c/pay/cs_test_123",
            fetch_redirect_response=False,
        )
        orden = Orden.objects.get()
        self.assertEqual(orden.estado, Orden.Estado.PENDIENTE)
        self.assertEqual(orden.sesion_stripe, "cs_test_123")
        parametros = crear.call_args.kwargs["params"]
        self.assertEqual(parametros["line_items"][0]["price_data"]["unit_amount"], 15900)
        self.assertEqual(parametros["client_reference_id"], str(orden.id))
        self.assertEqual(parametros["allowed_payment_method_types"], ["card", "oxxo"])

    def crear_orden(self):
        return Orden.objects.create(
            comprador=self.lectora, libro=self.libro, precio="159.00",
            sesion_stripe="cs_test_123",
        )

    def enviar_evento(self, cuerpo, firma):
        return self.client.post(
            reverse("webhook_stripe"), cuerpo,
            content_type="application/json", headers={"Stripe-Signature": firma},
        )

    def evento_pagado(self, tipo="checkout.session.completed"):
        return json.dumps({
            "id": "evt_prueba",
            "object": "event",
            "type": tipo,
            "data": {"object": {
                "object": "checkout.session",
                "id": "cs_test_123",
                "payment_status": "paid",
            }},
        })

    def test_webhook_marca_la_orden_como_pagada(self):
        orden = self.crear_orden()
        cuerpo = self.evento_pagado()
        respuesta = self.enviar_evento(cuerpo, firmar(cuerpo))
        self.assertEqual(respuesta.status_code, 200)
        orden.refresh_from_db()
        self.assertEqual(orden.estado, Orden.Estado.PAGADA)
        self.assertIsNotNone(orden.fecha_pago)
        self.assertEqual(len(mail.outbox), 1)

    def test_webhook_marca_orden_oxxo_pagada(self):
        orden = self.crear_orden()
        cuerpo = self.evento_pagado("checkout.session.async_payment_succeeded")
        respuesta = self.enviar_evento(cuerpo, firmar(cuerpo))
        self.assertEqual(respuesta.status_code, 200)
        orden.refresh_from_db()
        self.assertEqual(orden.estado, Orden.Estado.PAGADA)
        self.assertEqual(len(mail.outbox), 1)

    def test_webhook_rechaza_firma_falsa(self):
        orden = self.crear_orden()
        cuerpo = self.evento_pagado()
        respuesta = self.enviar_evento(cuerpo, firmar(cuerpo, "whsec_otro"))
        self.assertEqual(respuesta.status_code, 400)
        orden.refresh_from_db()
        self.assertEqual(orden.estado, Orden.Estado.PENDIENTE)

    def test_webhook_repetido_no_cambia_la_fecha(self):
        orden = self.crear_orden()
        cuerpo = self.evento_pagado()
        self.enviar_evento(cuerpo, firmar(cuerpo))
        orden.refresh_from_db()
        primera_fecha = orden.fecha_pago
        self.enviar_evento(cuerpo, firmar(cuerpo))
        orden.refresh_from_db()
        self.assertEqual(orden.fecha_pago, primera_fecha)
        self.assertEqual(len(mail.outbox), 1)

    def test_detalle_muestra_que_ya_compro_el_libro(self):
        self.crear_orden()
        Orden.objects.update(estado=Orden.Estado.PAGADA)
        self.client.force_login(self.lectora)
        respuesta = self.client.get(self.libro.get_absolute_url())
        self.assertContains(respuesta, "Ya lo compraste")
        self.assertNotContains(respuesta, ">Comprar</button>")

    def test_accion_admin_cancela_pendientes_y_requiere_permiso_de_cambio(self):
        pendiente = self.crear_orden()
        pagada = self.crear_orden()
        pagada.estado = Orden.Estado.PAGADA
        pagada.save(update_fields=["estado"])
        usuario_admin = get_user_model().objects.create_user(
            username="admin", is_staff=True
        )
        admin_ordenes = OrdenAdmin(Orden, AdminSite())
        request = RequestFactory().post("/admin/")
        request.user = usuario_admin

        self.assertNotIn("cancelar_ordenes", admin_ordenes.get_actions(request))
        permiso = Permission.objects.get(
            content_type__app_label="ordenes", codename="change_orden"
        )
        usuario_admin.user_permissions.add(permiso)
        request.user = get_user_model().objects.get(pk=usuario_admin.pk)
        self.assertIn("cancelar_ordenes", admin_ordenes.get_actions(request))

        with patch.object(admin_ordenes, "message_user"):
            admin_ordenes.cancelar_ordenes(request, Orden.objects.all())

        pendiente.refresh_from_db()
        pagada.refresh_from_db()
        self.assertEqual(pendiente.estado, Orden.Estado.CANCELADA)
        self.assertEqual(pagada.estado, Orden.Estado.PAGADA)

    def test_mis_compras_solo_muestra_las_propias(self):
        self.crear_orden()
        otro = get_user_model().objects.create_user(
            username="otro", email="otro@ejemplo.mx", password="Clave-segura-2026"
        )
        self.client.force_login(otro)
        respuesta = self.client.get(reverse("mis_ordenes"))
        self.assertContains(respuesta, "Todavía no has comprado ningún libro.")
        self.client.force_login(self.lectora)
        respuesta = self.client.get(reverse("mis_ordenes"))
        self.assertContains(respuesta, "Aura")

    def test_mis_compras_con_tres_ordenes_hace_tres_consultas(self):
        libros = [
            Libro.objects.create(
                titulo=f"Libro {numero}",
                autor="Autora",
                precio="100.00",
            )
            for numero in range(3)
        ]
        for libro in libros:
            Orden.objects.create(
                comprador=self.lectora,
                libro=libro,
                precio=libro.precio,
            )
        self.client.force_login(self.lectora)

        with self.assertNumQueries(3):
            respuesta = self.client.get(reverse("mis_ordenes"))

        for libro in libros:
            self.assertContains(respuesta, libro.titulo)