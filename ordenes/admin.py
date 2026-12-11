# ordenes/admin.py
from django.contrib import admin, messages

from .models import Orden


@admin.register(Orden)
class OrdenAdmin(admin.ModelAdmin):
    list_display = ["libro", "comprador", "precio", "estado", "creada"]
    list_filter = ["estado"]
    readonly_fields = ["sesion_stripe", "fecha_pago"]
    actions = ["cancelar_ordenes"]

    @admin.action(
        description="Cancelar órdenes pendientes",
        permissions=["change"],
    )
    def cancelar_ordenes(self, request, queryset):
        cantidad = queryset.filter(estado=Orden.Estado.PENDIENTE).update(
            estado=Orden.Estado.CANCELADA
        )
        if cantidad:
            self.message_user(
                request,
                f"Se cancelaron {cantidad} órdenes pendientes.",
                messages.SUCCESS,
            )
        else:
            self.message_user(
                request,
                "No había órdenes pendientes para cancelar.",
                messages.WARNING,
            )