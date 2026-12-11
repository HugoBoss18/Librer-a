from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction


PERMISOS_POR_GRUPO = {
    "Catálogo": ("add_libro", "change_libro", "delete_libro"),
    "Moderación": ("moderar_resenas",),
}


class Command(BaseCommand):
    help = "Crea los grupos del catálogo y de moderación con sus permisos."

    @transaction.atomic
    def handle(self, *args, **options):
        for nombre, codenames in PERMISOS_POR_GRUPO.items():
            grupo, _ = Group.objects.get_or_create(name=nombre)
            for codename in codenames:
                permiso = Permission.objects.get(
                    content_type__app_label="libros",
                    codename=codename,
                )
                grupo.permissions.add(permiso)
            self.stdout.write(self.style.SUCCESS(f"Grupo {nombre} configurado."))
