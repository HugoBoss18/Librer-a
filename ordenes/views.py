
import stripe

from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.mail import send_mail
from django.db import transaction
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.views.generic import ListView, TemplateView

from libros.models import Libro

from .models import Orden


def cliente_stripe():
    return stripe.StripeClient(settings.STRIPE_SECRET_KEY)


class VistaComprarLibro(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        libro = get_object_or_404(Libro, pk=pk)
        orden = Orden.objects.create(
            comprador=request.user, libro=libro, precio=libro.precio
        )

        url_exito = request.build_absolute_uri(reverse("orden_exito"))

        sesion = cliente_stripe().v1.checkout.sessions.create(
            params={
                "mode": "payment",
                "allowed_payment_method_types": ["card", "oxxo"],
                "line_items": [
                    {
                        "price_data": {
                            "currency": "mxn",
                            "unit_amount": int(orden.precio * 100),
                            "product_data": {"name": libro.titulo},
                        },
                        "quantity": 1,
                    }
                ],
                "customer_email": request.user.email,
                "client_reference_id": str(orden.id),
                "success_url": url_exito + "?session_id={CHECKOUT_SESSION_ID}",
                "cancel_url": request.build_absolute_uri(libro.get_absolute_url()),
            }
        )

        orden.sesion_stripe = sesion.id
        orden.save(update_fields=["sesion_stripe"])

        return redirect(sesion.url)


class VistaMisOrdenes(LoginRequiredMixin, ListView):
    model = Orden
    template_name = "ordenes/mis_ordenes.html"
    context_object_name = "ordenes"

    def get_queryset(self):
        return (
            Orden.objects.filter(comprador=self.request.user)
            .select_related("libro")
        )


class VistaOrdenExito(LoginRequiredMixin, TemplateView):
    template_name = "ordenes/exito.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        session_id = self.request.GET.get("session_id")

        if session_id:
            contexto["orden"] = Orden.objects.filter(
                comprador=self.request.user,
                sesion_stripe=session_id,
            ).select_related("libro").first()

        return contexto


@csrf_exempt
@require_POST
def webhook_stripe(request):
    try:
        evento = cliente_stripe().construct_event(
            request.body,
            request.headers.get("Stripe-Signature"),
            settings.STRIPE_WEBHOOK_SECRET,
        )
    except (ValueError, stripe.SignatureVerificationError):
        return HttpResponseBadRequest()

    if evento.type in {
        "checkout.session.completed",
        "checkout.session.async_payment_succeeded",
    }:
        sesion = evento.data.object
        if sesion.payment_status == "paid":
            with transaction.atomic():
                orden = (
                    Orden.objects.filter(
                        sesion_stripe=sesion.id,
                        estado=Orden.Estado.PENDIENTE,
                    )
                    .select_related("comprador", "libro")
                    .first()
                )
                if orden and Orden.objects.filter(
                    pk=orden.pk, estado=Orden.Estado.PENDIENTE
                ).update(estado=Orden.Estado.PAGADA, fecha_pago=timezone.now()):
                    send_mail(
                        subject=f"Confirmación de compra: {orden.libro.titulo}",
                        message=(
                            f"Hola {orden.comprador.get_username()},\n\n"
                            f"Confirmamos tu pago de ${orden.precio} por "
                            f"{orden.libro.titulo}.\n\n"
                            "Gracias por tu compra."
                        ),
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[orden.comprador.email],
                        fail_silently=False,
                    )
    return HttpResponse()
